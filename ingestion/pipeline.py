# ingestion/pipeline.py — one PDF in, one processed document out
#
#   parse_pdf -> extract_headings -> build_tree -> render sections -> validate
#   -> metadata + report  (-> summaries, if enabled)
#
# Descriptive metadata (title, edition, publisher, ...) is never guessed. It
# comes from the PDF's own metadata or from a JSON sidecar the user writes
# (fields of DocumentMetadata), passed with --metadata or placed next to the
# PDF as <name>.meta.json.

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from fpga_knowledge.config import Settings, get_settings
from fpga_knowledge.models import DocumentMetadata, DocumentTree, ProcessingReport
from ingestion.processors.content_extractor import own_end_page, render_section, split_sections
from ingestion.processors.heading_extractor import extract_headings
from ingestion.processors.hierarchy_builder import build_tree, local_id
from ingestion.processors.pdf_parser import parse_pdf
from fpga_knowledge.storage import DocumentStore
from ingestion.validation import build_report


def process_document(pdf_path: Path, *, document_id: str | None = None, metadata_path: Path | None = None,
                     storage: DocumentStore | None = None, settings: Settings | None = None,
                     use_cache: bool = True) -> ProcessingReport:
    settings = settings or get_settings()
    storage = storage or DocumentStore(settings.kb_output_dir)
    pdf_path = Path(pdf_path)
    sidecar = _sidecar(pdf_path, metadata_path)
    document_id = document_id or sidecar.get("document_id") or _slug(pdf_path.stem)
    document_type = sidecar.get("document_type", "technical_document")

    parsed = parse_pdf(pdf_path, storage.cache_dir(), reuse_cache=use_cache)
    headings, heading_stats, heading_warnings = extract_headings(parsed, standard="standard" in document_type)
    preamble, bodies = split_sections(parsed.blocks, headings)
    roots, nodes = build_tree(headings, [own_end_page(h, b) for h, b in zip(headings, bodies)], document_id)

    storage.clear(document_id, "sections")
    rendered = {"tables": 0, "code_blocks": 0, "code_merged": 0,
                "bookmarks_missing": sum(h.span == 0 for h in headings)}
    tree = DocumentTree(document_id=document_id, title=sidecar.get("title") or parsed.pdf_metadata.get("title") or pdf_path.stem,
                        edition=sidecar.get("edition"), document_type=document_type,
                        page_count=parsed.page_count, children=roots)
    if preamble:
        out = render_section({"document_id": document_id, "node_id": None, "title": tree.title,
                              "pages": [preamble[0].page, preamble[-1].page_end]}, None, preamble)
        tree.content_ref = storage.write_text(document_id, "sections/_front.md", out.markdown)
        _count(rendered, out, preamble)
    for node, heading, body in zip(nodes, headings, bodies):
        front = {"document_id": document_id, "node_id": node.node_id, "section_number": node.section_number,
                 "title": node.title, "node_type": node.node_type.value, "parent_id": node.parent_id,
                 "pages": [node.page_start, node.page_end]}
        line = f"{heading.number} {heading.title}".strip() if heading.number else heading.title
        if heading.node_type.value in ("annex", "appendix", "chapter"):
            line = f"{heading.node_type.value.capitalize()} {heading.number} {heading.title}".strip()
        out = render_section(front, line, body)
        node.content_ref = storage.write_text(document_id, f"sections/{local_id(node.node_id)}.md", out.markdown)
        node.content_chars, node.tables, node.code_blocks = out.chars, out.tables, out.code_blocks
        _count(rendered, out, body)
    storage.save(document_id, tree)

    report = build_report(storage.load_tree(document_id), parsed, rendered, heading_stats, heading_warnings, storage, settings)
    storage.save(document_id, report)
    storage.save(document_id, _metadata(document_id, tree, parsed, pdf_path, sidecar, report))
    return report


def _count(rendered: dict[str, int], out, body) -> None:
    rendered["tables"] += out.tables
    rendered["code_blocks"] += out.code_blocks
    rendered["code_merged"] += sum(1 for b in body if b.kind == "code") - out.code_blocks


def _metadata(document_id, tree: DocumentTree, parsed, pdf_path: Path, sidecar: dict, report: ProcessingReport) -> DocumentMetadata:
    fields = {
        "title": tree.title,
        "publisher": parsed.pdf_metadata.get("author"),
        "document_type": tree.document_type,
        **{k: v for k, v in sidecar.items() if k not in ("document_id",)},
        "document_id": document_id,
        "source_file": str(pdf_path),
        "source_sha256": parsed.sha256,
        "page_count": parsed.page_count,
        "processing_status": report.status,
        "processed_at": datetime.now(timezone.utc),
        "tool_versions": {"docling": version("docling"), "pymupdf": version("pymupdf")},
    }
    return DocumentMetadata(**fields)


def _sidecar(pdf_path: Path, metadata_path: Path | None) -> dict:
    path = metadata_path or pdf_path.with_suffix(".meta.json")
    if path and Path(path).is_file():
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return {}


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_") or "document"
