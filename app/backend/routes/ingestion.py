# app/backend/routes/ingestion.py — ingestion API (dummy: nothing is parsed or stored)

from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.backend import dummy_data
from app.backend.schemas import Document, DocumentList, IngestResponse, IngestTextRequest

router = APIRouter(prefix="/api/ingestion", tags=["ingestion"])


@router.post("/files", response_model=IngestResponse, status_code=201)
async def ingest_files(files: list[UploadFile] = File(...)) -> IngestResponse:
    """Upload one or more files for ingestion."""
    documents = []
    for upload in files:
        content = await upload.read()  # measured, then discarded
        documents.append(
            dummy_data.add_document(upload.filename or "untitled", "file", len(content))
        )
    return IngestResponse(documents=documents)


@router.post("/text", response_model=IngestResponse, status_code=201)
def ingest_text(body: IngestTextRequest) -> IngestResponse:
    """Ingest a block of pasted text."""
    size = len(body.text.encode("utf-8"))
    return IngestResponse(documents=[dummy_data.add_document(body.title.strip(), "text", size)])


@router.get("/documents", response_model=DocumentList)
def list_documents() -> DocumentList:
    documents = dummy_data.list_documents()
    return DocumentList(documents=documents, total=len(documents))


@router.get("/documents/{doc_id}", response_model=Document)
def get_document(doc_id: str) -> Document:
    document = dummy_data.get_document(doc_id)
    if document is None:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
    return document


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str) -> None:
    if not dummy_data.delete_document(doc_id):
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
