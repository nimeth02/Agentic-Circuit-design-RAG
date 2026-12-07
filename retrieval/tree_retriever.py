# retrieval/tree_retriever.py — navigate stored hierarchies
#
# Vectorless: lookups are by node id, parent/child links and titles. Node ids
# are "<document_id>/<local_id>", so one id is enough to find its document.
# Results are plain dicts (JSON-ready for agent tools); the nested `children`
# list is replaced by `child_ids` everywhere except in get_document_tree().

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fpga_knowledge.config import get_settings
from fpga_knowledge.models import Node
from fpga_knowledge.storage import DocumentStore, body_text


class TreeRetriever:
    def __init__(self, root: Path | None = None) -> None:
        self.storage = DocumentStore(root or get_settings().kb_output_dir)
        self._tree = lru_cache(maxsize=16)(self.storage.load_tree)

    def document_ids(self) -> list[str]:
        return self.storage.document_ids()

    def get_document_tree(self, document_id: str) -> dict:
        return self._tree(document_id).model_dump(mode="json")

    def get_top_level_sections(self, document_id: str) -> list[dict]:
        """Level-1 nodes of a document (clauses, annexes, front matter), flat,
        each with the number of direct children."""
        return [_flat(n) | {"child_count": len(n.children)} for n in self._tree(document_id).children]

    def get_section(self, node_id: str) -> dict:
        return _flat(self._node(node_id))

    def get_children(self, node_id: str) -> list[dict]:
        return [_flat(child) for child in self._node(node_id).children]

    def get_parent(self, node_id: str) -> dict | None:
        node = self._node(node_id)
        return _flat(self._node(node.parent_id)) if node.parent_id else None

    def get_section_content(self, node_id: str) -> str:
        """The original extracted text (front matter removed)."""
        node = self._node(node_id)
        if not node.content_ref:
            return ""
        return body_text(self.storage.read_text(_document_id(node_id), node.content_ref))

    def get_section_summary(self, node_id: str) -> str | None:
        node = self._node(node_id)
        if not node.summary_ref:
            return None
        return body_text(self.storage.read_text(_document_id(node_id), node.summary_ref))

    def get_section_with_context(self, node_id: str, include_parent: bool = True,
                                 include_children: bool = True, include_content: bool = True) -> dict:
        node = self._node(node_id)
        result = {
            "section": _flat(node),
            "pages": [node.page_start, node.page_end],
            "breadcrumbs": [_flat(a) for a in self._ancestors(node_id)],
        }
        if include_content:
            result["content"] = self.get_section_content(node_id)
            result["summary"] = self.get_section_summary(node_id)
        if include_parent:
            result["parent"] = self.get_parent(node_id)
        if include_children:
            result["children"] = self.get_children(node_id)
        return result

    def search_sections_by_title(self, query: str, document_id: str | None = None, limit: int = 10) -> list[dict]:
        """Rank sections by how many query words appear in their title or number.
        An exact section number ("3.2.1") ranks first."""
        words = [w for w in query.lower().split() if w]
        if not words:
            return []
        scored = []
        for doc_id in [document_id] if document_id else self.document_ids():
            for node in self._tree(doc_id).walk():
                title = node.title.lower()
                number = (node.section_number or "").lower()
                hits = sum(1 for w in words if w in title or w == number)
                if hits:
                    exact = number in words
                    scored.append((exact, hits / len(words), -len(title), _flat(node)))
        scored.sort(key=lambda s: s[:3], reverse=True)
        return [s[3] for s in scored[:limit]]

    # ── internals ──
    def _node(self, node_id: str) -> Node:
        for node in self._tree(_document_id(node_id)).walk():
            if node.node_id == node_id:
                return node
        raise KeyError(f"unknown node {node_id!r}")

    def _ancestors(self, node_id: str) -> list[Node]:
        chain: list[Node] = []
        node = self._node(node_id)
        while node.parent_id:
            node = self._node(node.parent_id)
            chain.append(node)
        return chain[::-1]


def _document_id(node_id: str) -> str:
    if "/" not in node_id:
        raise KeyError(f"node ids look like '<document_id>/<local_id>', got {node_id!r}")
    return node_id.split("/", 1)[0]


def _flat(node: Node) -> dict:
    return node.model_dump(mode="json", exclude={"children"})


# Module-level functions bound to the configured output directory.
_default: TreeRetriever | None = None


def _retriever() -> TreeRetriever:
    global _default
    if _default is None:
        _default = TreeRetriever()
    return _default


def get_document_tree(document_id: str) -> dict:
    return _retriever().get_document_tree(document_id)


def get_top_level_sections(document_id: str) -> list[dict]:
    return _retriever().get_top_level_sections(document_id)


def get_children(node_id: str) -> list[dict]:
    return _retriever().get_children(node_id)


def get_parent(node_id: str) -> dict | None:
    return _retriever().get_parent(node_id)


def get_section(node_id: str) -> dict:
    return _retriever().get_section(node_id)


def get_section_content(node_id: str) -> str:
    return _retriever().get_section_content(node_id)


def get_section_with_context(node_id: str, **options) -> dict:
    return _retriever().get_section_with_context(node_id, **options)
