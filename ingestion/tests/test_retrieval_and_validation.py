"""End-to-end over synthetic blocks: pipeline stages after parsing, storage,
validation and the retrieval API. No PDF, no Docling."""
from __future__ import annotations

import pytest

from fpga_knowledge.models import DocumentTree
from ingestion.processors.content_extractor import own_end_page, render_section, split_sections
from ingestion.processors.heading_extractor import extract_headings
from ingestion.processors.hierarchy_builder import build_tree, local_id
from retrieval import TreeRetriever
from fpga_knowledge.storage import DocumentStore
from ingestion.validation import build_report, check_structure


@pytest.fixture
def kb(parsed, settings):
    """A processed synthetic document on disk."""
    storage = DocumentStore(settings.kb_output_dir)
    headings, stats, warnings = extract_headings(parsed, standard=True)
    preamble, bodies = split_sections(parsed.blocks, headings)
    roots, nodes = build_tree(headings, [own_end_page(h, b) for h, b in zip(headings, bodies)], "MINI")
    rendered = {"tables": 0, "code_blocks": 0, "code_merged": 0}
    for node, heading, body in zip(nodes, headings, bodies):
        out = render_section({"node_id": node.node_id}, f"{heading.number or ''} {heading.title}".strip(), body)
        node.content_ref = storage.write_text("MINI", f"sections/{local_id(node.node_id)}.md", out.markdown)
        node.content_chars, node.tables, node.code_blocks = out.chars, out.tables, out.code_blocks
        rendered["tables"] += out.tables
        rendered["code_blocks"] += out.code_blocks
    tree = DocumentTree(document_id="MINI", title="Mini standard", document_type="language_standard",
                        page_count=6, children=roots)
    storage.save("MINI", tree)
    report = build_report(storage.load_tree("MINI"), parsed, rendered, stats, warnings, storage, settings)
    storage.save("MINI", report)
    return storage, report


def test_report_passes_and_counts(kb):
    storage, report = kb
    assert report.passed, [c for c in report.checks if not c.passed]
    assert report.status == "completed"
    assert (report.total_headings, report.total_sections, report.total_subsections) == (7, 4, 3)
    assert report.total_tables == 1 and report.total_code_blocks == 1
    assert {c.name for c in report.checks} >= {"unique_node_ids", "parent_child_consistent", "page_ranges_valid",
                                               "section_numbering_preserved", "content_refs_exist", "text_coverage",
                                               "tables_preserved", "code_blocks_preserved", "page_count_matches"}


def test_validation_detects_corruption(kb, settings):
    storage, _ = kb
    tree = storage.load_tree("MINI")
    nodes = list(tree.walk())
    nodes[1].section_number = "1.3"                 # 1.1 renamed: numbering gap + child not under 1? (1.3 is under 1)
    nodes[2].page_end = 6                           # child beyond parent
    nodes[0].children.append(nodes[0].children[0])  # duplicate id
    nodes[3].content_ref = "sections/missing.md"
    checks, _ = check_structure(tree, storage, settings)
    failed = {c.name for c in checks if not c.passed}
    assert failed == {"unique_node_ids", "page_ranges_valid", "section_numbering_preserved", "content_refs_exist"}


def test_extraction_checks_fail_on_lost_text_and_pages(kb, parsed, settings):
    storage, _ = kb
    parsed.stats["words_claimed"] = 900
    parsed.parsed_page_count = 5
    parsed.unclaimed = {3: ["lost", "words"]}
    report = build_report(storage.load_tree("MINI"), parsed, {"tables": 0, "code_blocks": 1, "code_merged": 0}, {}, [], storage, settings)
    failed = {c.name for c in report.checks if not c.passed}
    assert failed == {"text_coverage", "page_count_matches", "tables_preserved"}
    assert report.status == "failed"
    assert any("p3: 2 word(s)" in w for w in report.warnings)


def test_table_regions_without_words_of_their_own_are_not_missing_tables(kb, parsed, settings):
    storage, _ = kb
    parsed.stats.update({"docling_table": 3, "tables_without_text_kept_as_figures": 1,
                         "tables_repeating_another_block_skipped": 1})
    report = build_report(storage.load_tree("MINI"), parsed, {"tables": 1, "code_blocks": 1, "code_merged": 0}, {}, [], storage, settings)
    check = next(c for c in report.checks if c.name == "tables_preserved")
    assert check.passed and "kept as figures" in check.detail and "repeating other blocks" in check.detail


def test_retrieval_functions(kb, settings):
    r = TreeRetriever(settings.kb_output_dir)
    assert r.document_ids() == ["MINI"]
    tree = r.get_document_tree("MINI")
    assert tree["document_id"] == "MINI" and tree["children"][0]["node_id"] == "MINI/clause_1"

    children = r.get_children("MINI/clause_1")
    assert [c["section_number"] for c in children] == ["1.1"]
    assert "children" not in children[0] and children[0]["child_ids"] == ["MINI/clause_1_1_1", "MINI/clause_1_1_2"]
    assert r.get_parent("MINI/clause_1_1_1")["node_id"] == "MINI/clause_1_1"
    assert r.get_parent("MINI/clause_1") is None
    assert r.get_section("MINI/annex_a")["title"] == "(informative) Syntax summary"

    content = r.get_section_content("MINI/clause_1")
    assert content.startswith("# 1 Design entities") and "shall have an interface" in content
    assert not content.startswith("---")

    ctx = r.get_section_with_context("MINI/clause_1_1_1")
    assert ctx["pages"] == [3, 3]
    assert [b["node_id"] for b in ctx["breadcrumbs"]] == ["MINI/clause_1", "MINI/clause_1_1"]
    assert ctx["parent"]["section_number"] == "1.1" and ctx["children"] == []
    assert "entity header" in ctx["content"] and ctx["summary"] is None
    assert set(r.get_section_with_context("MINI/clause_1", include_content=False)) == {"section", "pages", "breadcrumbs", "parent", "children"}

    hits = r.search_sections_by_title("entity declarations")
    assert hits[0]["node_id"] == "MINI/clause_1_1"
    assert r.search_sections_by_title("1.1.1")[0]["section_number"] == "1.1.1"
    assert r.search_sections_by_title("nothing matches here") == []
    with pytest.raises(KeyError):
        r.get_section("MINI/clause_99")
    with pytest.raises(KeyError):
        r.get_section("no_document_prefix")
