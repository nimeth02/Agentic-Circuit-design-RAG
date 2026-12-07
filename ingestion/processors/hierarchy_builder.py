# ingestion/processors/hierarchy_builder.py — flat headings -> tree of Nodes
#
# Pure function of the heading list: each heading becomes a child of the
# nearest preceding heading with a smaller level. Page ranges of parents are
# widened to cover their descendants.

from __future__ import annotations

import re

from fpga_knowledge.models import Heading, Node, NodeType

_PREFIX = {NodeType.CLAUSE: "clause", NodeType.SUBCLAUSE: "clause", NodeType.ANNEX: "annex",
           NodeType.APPENDIX: "appendix", NodeType.CHAPTER: "chapter",
           NodeType.SECTION: "section", NodeType.SUBSECTION: "section", NodeType.FRONT_MATTER: "front"}


def build_tree(headings: list[Heading], own_end_pages: list[int], document_id: str) -> tuple[list[Node], list[Node]]:
    """Return (top-level nodes, all nodes in reading order).
    `own_end_pages[i]` is the last page of heading i's own content."""
    roots: list[Node] = []
    ordered: list[Node] = []
    stack: list[Node] = []
    used: set[str] = set()
    for heading, end in zip(headings, own_end_pages):
        node = Node(
            node_id=f"{document_id}/{_local_id(heading, used)}",
            title=heading.title, section_number=heading.number, node_type=heading.node_type,
            level=heading.level, page_start=heading.page, page_end=max(heading.page, end),
        )
        while stack and stack[-1].level >= heading.level:
            stack.pop()
        if stack:
            node.parent_id = stack[-1].node_id
            stack[-1].children.append(node)
        else:
            roots.append(node)
        stack.append(node)
        ordered.append(node)
    for root in roots:
        _cover_descendants(root)
    return roots, ordered


def local_id(node_id: str) -> str:
    return node_id.rsplit("/", 1)[-1]


def _local_id(heading: Heading, used: set[str]) -> str:
    if heading.number:
        prefix = _PREFIX[heading.node_type]
        if heading.number[0].isalpha() and heading.node_type in (NodeType.SUBCLAUSE, NodeType.SUBSECTION):
            prefix = "annex" if heading.node_type is NodeType.SUBCLAUSE else "appendix"
        base = f"{prefix}_{heading.number.replace('.', '_').lower()}"
    else:
        base = re.sub(r"[^a-z0-9]+", "_", heading.title.lower()).strip("_")[:48] or "section"
    candidate, n = base, 1
    while candidate in used:
        n += 1
        candidate = f"{base}_{n}"
    used.add(candidate)
    return candidate


def _cover_descendants(node: Node) -> int:
    for child in node.children:
        node.page_end = max(node.page_end, _cover_descendants(child))
    return node.page_end
