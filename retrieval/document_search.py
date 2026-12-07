# retrieval/document_search.py — title search across the knowledge base

from __future__ import annotations

from retrieval.tree_retriever import _retriever


def search_sections_by_title(query: str, document_id: str | None = None, limit: int = 10) -> list[dict]:
    return _retriever().search_sections_by_title(query, document_id, limit)
