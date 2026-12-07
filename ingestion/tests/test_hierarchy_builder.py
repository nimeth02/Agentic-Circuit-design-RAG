import pytest

from fpga_knowledge.models import Heading, NodeType
from ingestion.processors.hierarchy_builder import build_tree, local_id


def test_tree_nesting_ids_and_pages(mini_headings):
    roots, ordered = build_tree(mini_headings, [1, 1, 2, 4, 6], "DOC")
    assert [r.node_id for r in roots] == ["DOC/clause_1", "DOC/clause_2", "DOC/annex_a"]
    one = roots[0]
    assert one.child_ids == ["DOC/clause_1_1"]
    assert one.children[0].child_ids == ["DOC/clause_1_1_1"]
    assert one.children[0].parent_id == "DOC/clause_1"
    assert (one.page_start, one.page_end) == (1, 2)          # widened over descendants
    assert (roots[1].page_start, roots[1].page_end) == (3, 4)
    assert [n.node_id for n in ordered] == [n.node_id for r in roots for n in r.walk()]
    assert local_id("DOC/annex_a") == "annex_a"


def test_arbitrary_depth_and_gap_attaches_to_nearest_ancestor():
    headings = [
        Heading(0, "A", "1", NodeType.CLAUSE, 1, 1),
        Heading(1, "B", "1.1", NodeType.SUBCLAUSE, 2, 1),
        Heading(2, "C", "1.1.1.1", NodeType.SUBCLAUSE, 4, 1),   # 1.1.1 missing in the source
        Heading(3, "D", "1.1.1.1.1", NodeType.SUBCLAUSE, 5, 2),
        Heading(4, "E", "1.2", NodeType.SUBCLAUSE, 2, 2),
    ]
    roots, ordered = build_tree(headings, [1] * 5, "DOC")
    deep = roots[0].children[0].children[0]
    assert deep.section_number == "1.1.1.1" and deep.children[0].section_number == "1.1.1.1.1"
    assert roots[0].children[1].section_number == "1.2"
    assert len({n.node_id for n in ordered}) == 5


def test_unnumbered_titles_get_slug_ids_and_are_deduplicated():
    headings = [Heading(0, "Introduction", None, NodeType.FRONT_MATTER, 1, 1),
                Heading(1, "Introduction", None, NodeType.FRONT_MATTER, 1, 2),
                Heading(2, "Ch Two", "2", NodeType.CHAPTER, 1, 3),
                Heading(3, "Sub", "2.1", NodeType.SUBSECTION, 2, 3)]
    roots, _ = build_tree(headings, [1, 2, 3, 3], "D")
    assert [r.node_id for r in roots] == ["D/introduction", "D/introduction_2", "D/chapter_2"]
    assert roots[2].children[0].node_id == "D/section_2_1"


def test_page_end_never_before_page_start():
    roots, _ = build_tree([Heading(0, "X", "1", NodeType.CLAUSE, 1, 7)], [3], "D")
    assert roots[0].page_end == 7
    with pytest.raises(ValueError):
        roots[0].model_copy(update={"page_end": 2}).model_validate(roots[0].model_dump() | {"page_end": 2})
