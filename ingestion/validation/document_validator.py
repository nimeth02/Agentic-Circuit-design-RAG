# ingestion/validation/document_validator.py — checks and the processing report
#
# Structural checks run on the STORED artefacts (tree.json + section files),
# not on in-memory objects, so they validate what later readers will see.
# Extraction checks compare what the PDF contains with what reached the
# sections. A completed parse is not a passed check.

from __future__ import annotations

import re
from collections import Counter

from fpga_knowledge.config import Settings, get_settings
from fpga_knowledge.models import Check, DocumentTree, Node, ProcessingReport
from ingestion.processors.pdf_parser import ParsedDocument
from fpga_knowledge.storage import DocumentStore


def check_structure(tree: DocumentTree, storage: DocumentStore, settings: Settings | None = None) -> tuple[list[Check], list[str]]:
    settings = settings or get_settings()
    nodes = list(tree.walk())
    checks: list[Check] = []
    warnings: list[str] = []
    ids = Counter(n.node_id for n in nodes)
    dupes = sorted(i for i, c in ids.items() if c > 1)
    checks.append(Check(name="unique_node_ids", passed=not dupes,
                        detail=f"{len(nodes)} nodes" + (f"; duplicates: {dupes}" if dupes else "")))

    bad_links = []
    for node in nodes:
        for child in node.children:
            if child.parent_id != node.node_id:
                bad_links.append(f"{child.node_id} has parent_id {child.parent_id!r}, is under {node.node_id}")
            if child.level <= node.level:
                bad_links.append(f"{child.node_id} level {child.level} not below parent level {node.level}")
    for root in tree.children:
        if root.parent_id is not None:
            bad_links.append(f"top-level {root.node_id} has parent_id {root.parent_id!r}")
    orphans = [n.node_id for n in nodes if n.parent_id and n.parent_id not in ids]
    checks.append(Check(name="parent_child_consistent", passed=not bad_links and not orphans,
                        detail="; ".join(bad_links + [f"orphan {o}" for o in orphans])[:1000]))

    bad_pages = []
    previous = 0
    for node in nodes:
        if not 1 <= node.page_start <= node.page_end <= tree.page_count:
            bad_pages.append(f"{node.node_id}: {node.page_start}-{node.page_end}")
        if node.page_start < previous:
            bad_pages.append(f"{node.node_id} starts on p{node.page_start} before the preceding node (p{previous})")
        previous = node.page_start
        for child in node.children:
            if not node.page_start <= child.page_start and child.page_end <= node.page_end:
                bad_pages.append(f"{child.node_id} outside its parent's pages")
    checks.append(Check(name="page_ranges_valid", passed=not bad_pages, detail="; ".join(bad_pages)[:1000]))

    numbering = _check_numbering(tree)
    checks.append(Check(name="section_numbering_preserved", passed=not numbering, detail="; ".join(numbering)[:1000]))

    missing, empty, large = [], [], []
    for node in nodes:
        if not node.content_ref or not storage.exists(tree.document_id, node.content_ref):
            missing.append(node.node_id)
            continue
        text = storage.read_text(tree.document_id, node.content_ref)
        heading_line = next((ln for ln in text.splitlines() if ln.startswith("# ")), "")
        if node.section_number and node.section_number not in heading_line:
            missing.append(f"{node.node_id} (number {node.section_number} not in its heading line)")
        if node.content_chars == 0 and not node.children:
            empty.append(node.node_id)
        if node.content_chars > settings.large_section_chars:
            large.append(f"{node.node_id} ({node.content_chars} chars)")
    checks.append(Check(name="content_refs_exist", passed=not missing, detail="; ".join(missing)[:1000]))
    if empty:
        warnings.append(f"{len(empty)} leaf section(s) without content: {', '.join(empty[:10])}")
    if large:
        warnings.append(f"{len(large)} large section(s) not split (no sub-headings in the source): {', '.join(large)}")
    return checks, warnings


def _check_numbering(tree: DocumentTree) -> list[str]:
    """Child numbers extend the parent's; siblings run without gaps or repeats."""
    problems: list[str] = []
    numbers = Counter(n.section_number for n in tree.walk() if n.section_number)
    problems += [f"number {num} used {c} times" for num, c in numbers.items() if c > 1]

    def siblings(children: list[Node], parent: Node | None) -> None:
        numbered = [c for c in children if c.section_number]
        for child in numbered:
            if parent and parent.section_number and not child.section_number.startswith(parent.section_number + "."):
                problems.append(f"{child.section_number} is not under {parent.section_number}")
        last = {}
        for child in numbered:
            parts = re.split(r"[.]", child.section_number)
            prefix, tail = ".".join(parts[:-1]), parts[-1]
            prev = last.get(prefix)
            if prev is not None:
                if tail.isdigit() and prev.isdigit() and int(tail) != int(prev) + 1 or \
                   tail.isalpha() and prev.isalpha() and ord(tail) != ord(prev) + 1:
                    problems.append(f"{child.section_number} follows {prefix + '.' if prefix else ''}{prev}")
            last[prefix] = tail
        for child in children:
            siblings(child.children, child)

    siblings(tree.children, None)
    return problems


def check_extraction(parsed: ParsedDocument, rendered: dict[str, int], headings: int,
                     settings: Settings | None = None) -> tuple[list[Check], list[str]]:
    settings = settings or get_settings()
    s = parsed.stats
    checks = [
        Check(name="parser_completed", passed=parsed.parser_ok,
              detail="Docling status success" if parsed.parser_ok else "Docling reported a partial or failed conversion"),
        Check(name="page_count_matches", passed=parsed.page_count == parsed.parsed_page_count,
              detail=f"PDF {parsed.page_count} pages, parsed {parsed.parsed_page_count}"),
        Check(name="headings_found", passed=headings > 0, detail=f"{headings} headings"),
    ]
    # Counted as the parser's table blocks, like code below. Table regions without words of
    # their own never become one: a picture of a table stays as a figure, and a region drawn
    # over text that other blocks hold is not repeated.
    figures = int(s.get("tables_without_text_kept_as_figures", 0))
    repeats = int(s.get("tables_repeating_another_block_skipped", 0))
    tables_in = sum(1 for b in parsed.blocks if b.kind == "table")
    checks.append(Check(name="tables_preserved", passed=rendered["tables"] == tables_in,
                        detail=f"{tables_in} table regions parsed, {rendered['tables']} written "
                               f"({int(s.get('tables_as_markdown', 0))} as Markdown tables, "
                               f"{int(s.get('tables_as_aligned_text', 0))} as aligned text)"
                               + (f"; {figures} image(s) of a table kept as figures" if figures else "")
                               + (f"; {repeats} region(s) repeating other blocks skipped" if repeats else "")))
    code_in = sum(1 for b in parsed.blocks if b.kind == "code")
    checks.append(Check(name="code_blocks_preserved", passed=rendered["code_blocks"] >= code_in - rendered.get("code_merged", 0),
                        detail=f"{code_in} code blocks parsed, {rendered['code_blocks']} written "
                               f"(adjacent listings merged: {rendered.get('code_merged', 0)})"))
    coverage = s["words_claimed"] / s["words_total"] if s.get("words_total") else 1.0
    checks.append(Check(name="text_coverage", passed=coverage >= settings.min_text_coverage,
                        detail=f"{coverage:.4%} of the PDF's words are inside a parsed block "
                               f"(threshold {settings.min_text_coverage:.0%}); furniture removed: "
                               f"{int(s.get('furniture_header_footer_lines', 0))} header/footer lines, "
                               f"{int(s.get('furniture_margin_numbers', 0))} margin numbers"))
    if parsed.toc:
        checks.append(Check(name="bookmarks_located", passed=rendered.get("bookmarks_missing", 0) == 0,
                            detail=f"{rendered.get('bookmarks_missing', 0)} of {len(parsed.toc)} bookmarks not found in the text"))

    warnings = list(parsed.warnings)
    for page, words in sorted(parsed.unclaimed.items(), key=lambda kv: -len(kv[1]))[:20]:
        warnings.append(f"p{page}: {len(words)} word(s) in no parsed block: {' '.join(words)[:120]!r}")
    if len(parsed.unclaimed) > 20:
        warnings.append(f"... {len(parsed.unclaimed) - 20} more pages with unclaimed words")
    return checks, warnings


def build_report(tree: DocumentTree, parsed: ParsedDocument, rendered: dict[str, int],
                 extra_stats: dict[str, int], extra_warnings: list[str], storage: DocumentStore,
                 settings: Settings | None = None) -> ProcessingReport:
    settings = settings or get_settings()
    nodes = list(tree.walk())
    structure, w1 = check_structure(tree, storage, settings)
    extraction, w2 = check_extraction(parsed, rendered, len(nodes), settings)
    return ProcessingReport(
        document_id=tree.document_id,
        total_pages=parsed.page_count,
        total_headings=len(nodes),
        total_sections=len(tree.children),
        total_subsections=len(nodes) - len(tree.children),
        total_tables=rendered["tables"],
        total_code_blocks=rendered["code_blocks"],
        stats={**parsed.stats, **extra_stats, **{f"rendered_{k}": v for k, v in rendered.items()}},
        warnings=extra_warnings + w1 + w2,
        checks=extraction + structure,
    )
