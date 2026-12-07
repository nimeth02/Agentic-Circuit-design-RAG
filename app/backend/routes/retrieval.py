# app/backend/routes/retrieval.py — simple retrieval API (dummy: canned chunks)

from __future__ import annotations

import time

from fastapi import APIRouter

from app.backend import dummy_data
from app.backend.schemas import SearchRequest, SearchResponse

router = APIRouter(prefix="/api/retrieval", tags=["retrieval"])


@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest) -> SearchResponse:
    """Return the chunks most relevant to the query, best first."""
    started = time.perf_counter()
    results = dummy_data.search(body.query, body.top_k)
    return SearchResponse(
        query=body.query,
        results=results,
        took_ms=round((time.perf_counter() - started) * 1000, 2),
    )
