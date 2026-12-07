from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from fpga_knowledge.models import Check, DocumentMetadata, DocumentTree, Node, NodeType, ProcessingReport


def _meta(**over):
    base = dict(document_id="IEEE_1076_2000", title="IEEE Standard VHDL Language Reference Manual",
                source_file="x.pdf", source_sha256="a" * 64, page_count=299,
                processing_status="completed", processed_at=datetime.now(timezone.utc))
    return DocumentMetadata(**(base | over))


def test_metadata_accepts_valid_and_optional_fields():
    m = _meta(publisher="IEEE", edition="2000", incorporates=["IEEE Std 1076-1993", "IEEE Std 1076a-2000"])
    assert m.edition == "2000" and m.language is None and m.document_type == "technical_document"


@pytest.mark.parametrize("bad", [
    {"document_id": "has space"},
    {"document_id": "/slash"},
    {"processing_status": "done"},
    {"source_sha256": "not-a-hash"},
    {"page_count": 0},
    {"title": ""},
    {"publication_year": 2000},          # unknown field: typo in a sidecar must fail, not vanish
])
def test_metadata_rejects_invalid(bad):
    with pytest.raises(ValidationError):
        _meta(**bad)


def test_node_pages_and_child_ids_roundtrip():
    child = Node(node_id="D/clause_1_1", title="B", node_type=NodeType.SUBCLAUSE, level=2,
                 parent_id="D/clause_1", page_start=2, page_end=2)
    parent = Node(node_id="D/clause_1", title="A", section_number="1", node_type=NodeType.CLAUSE,
                  level=1, page_start=1, page_end=2, children=[child])
    tree = DocumentTree(document_id="D", title="T", document_type="language_standard", page_count=3, children=[parent])
    dumped = tree.model_dump_json()
    assert '"child_ids":["D/clause_1_1"]' in dumped.replace(" ", "").replace("\n", "")
    again = DocumentTree.model_validate_json(dumped)       # computed child_ids is ignored on load
    assert [n.node_id for n in again.walk()] == ["D/clause_1", "D/clause_1_1"]
    with pytest.raises(ValidationError):
        Node(node_id="D/x", title="x", node_type=NodeType.CLAUSE, level=1, page_start=5, page_end=4)


def test_report_status():
    report = ProcessingReport(document_id="D", total_pages=1, total_headings=1, total_sections=1, total_subsections=0,
                              total_tables=0, total_code_blocks=0, checks=[Check(name="a", passed=True)])
    assert report.passed and report.status == "completed"
    report.warnings.append("w")
    assert report.status == "completed_with_warnings"
    report.checks.append(Check(name="b", passed=False, detail="x"))
    assert report.status == "failed"
