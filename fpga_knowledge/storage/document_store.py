# fpga_knowledge/storage/document_store.py — files under <output>/<document_id>/
#
#   tree.json        hierarchy (DocumentTree)
#   metadata.json    DocumentMetadata
#   report.json      ProcessingReport
#   sections/*.md    original extracted text, one file per node
#   summaries/*.md   optional generated summaries (never mixed with sections)
#   _cache/          parser output keyed by source hash (reused on re-runs)

from __future__ import annotations

import shutil
from pathlib import Path

from pydantic import BaseModel

from fpga_knowledge.models import DocumentMetadata, DocumentTree, ProcessingReport


def body_text(section_markdown: str) -> str:
    """A stored section or summary without its front matter."""
    if section_markdown.startswith("---\n"):
        end = section_markdown.find("\n---\n", 4)
        if end != -1:
            return section_markdown[end + 5:].lstrip("\n")
    return section_markdown


class DocumentStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def document_dir(self, document_id: str) -> Path:
        return self.root / document_id

    def cache_dir(self) -> Path:
        return self.root / "_cache"

    def document_ids(self) -> list[str]:
        if not self.root.exists():
            return []
        return sorted(p.parent.name for p in self.root.glob("*/tree.json"))

    # text files, addressed by a reference relative to the document directory
    def write_text(self, document_id: str, ref: str, text: str) -> str:
        path = self.document_dir(document_id) / ref
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return ref

    def read_text(self, document_id: str, ref: str) -> str:
        return (self.document_dir(document_id) / ref).read_text(encoding="utf-8")

    def exists(self, document_id: str, ref: str) -> bool:
        return (self.document_dir(document_id) / ref).is_file()

    def clear(self, document_id: str, subdir: str) -> None:
        shutil.rmtree(self.document_dir(document_id) / subdir, ignore_errors=True)

    # JSON artefacts
    def save(self, document_id: str, model: BaseModel) -> Path:
        name = {DocumentTree: "tree", DocumentMetadata: "metadata", ProcessingReport: "report"}[type(model)]
        path = self.document_dir(document_id) / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(model.model_dump_json(indent=2), encoding="utf-8")
        return path

    def load_tree(self, document_id: str) -> DocumentTree:
        return DocumentTree.model_validate_json(self.read_text(document_id, "tree.json"))

    def load_metadata(self, document_id: str) -> DocumentMetadata:
        return DocumentMetadata.model_validate_json(self.read_text(document_id, "metadata.json"))

    def load_report(self, document_id: str) -> ProcessingReport:
        return ProcessingReport.model_validate_json(self.read_text(document_id, "report.json"))
