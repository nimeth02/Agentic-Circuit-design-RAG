# fpga_knowledge/models/metadata.py — document metadata and the processing report

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from fpga_knowledge.models.hierarchy import ID_PATTERN

Status = Literal["completed", "completed_with_warnings", "failed"]


class DocumentMetadata(BaseModel):
    """Document-level metadata. Descriptive fields come from the PDF's own
    metadata or a user-supplied sidecar file; nothing is guessed."""

    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(pattern=ID_PATTERN)
    title: str = Field(min_length=1)
    publisher: str | None = None
    edition: str | None = None
    document_type: str = "technical_document"
    language: str | None = None
    source_standard: str | None = None
    incorporates: list[str] = Field(default_factory=list)
    source_file: str
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    page_count: int = Field(ge=1)
    processing_status: Status
    processed_at: datetime
    tool_versions: dict[str, str] = Field(default_factory=dict)


class Check(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class ProcessingReport(BaseModel):
    document_id: str
    total_pages: int
    total_headings: int          # every node in the hierarchy
    total_sections: int          # top-level nodes
    total_subsections: int       # nodes below the top level
    total_tables: int
    total_code_blocks: int
    stats: dict[str, float] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)

    @computed_field
    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)

    @property
    def status(self) -> Status:
        if not self.passed:
            return "failed"
        return "completed_with_warnings" if self.warnings else "completed"
