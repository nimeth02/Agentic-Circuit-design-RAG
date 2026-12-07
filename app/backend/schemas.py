# app/backend/schemas.py — request/response shapes for the API

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class Document(BaseModel):
    id: str
    name: str
    source_type: Literal["file", "text"]
    size_bytes: int
    chunk_count: int
    status: Literal["ingested"]
    created_at: datetime


class IngestTextRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1)


class IngestResponse(BaseModel):
    documents: list[Document]


class DocumentList(BaseModel):
    documents: list[Document]
    total: int


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=60_000)   # the Hardware Agent sends its state under the question (its MAX_QUESTION_CHARS)
    caller: str = Field(default="api", min_length=1, max_length=60)   # who is asking, for the run history: "ui", "hardware-agent", ...


class Chunk(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    text: str
    score: float


class SearchResponse(BaseModel):
    query: str
    results: list[Chunk]
    took_ms: float
