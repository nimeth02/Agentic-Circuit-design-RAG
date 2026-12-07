# fpga_knowledge/models/hierarchy.py — the stored document tree
#
# Node          one section; node_id is "<document_id>/<local_id>"
# DocumentTree  the root: document facts plus the top-level nodes

from __future__ import annotations

from enum import Enum
from typing import Iterator

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_]*$"


class NodeType(str, Enum):
    CLAUSE = "clause"
    SUBCLAUSE = "subclause"
    ANNEX = "annex"
    APPENDIX = "appendix"
    CHAPTER = "chapter"
    SECTION = "section"
    SUBSECTION = "subsection"
    FRONT_MATTER = "front_matter"


class Node(BaseModel):
    model_config = ConfigDict(extra="ignore")

    node_id: str                 # "<document_id>/<local_id>", unique across the knowledge base
    title: str
    section_number: str | None = None
    node_type: NodeType
    level: int = Field(ge=1)
    parent_id: str | None = None
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)  # last page of the node including its descendants
    content_ref: str | None = None
    summary_ref: str | None = None
    content_chars: int = 0       # size of the node's own extracted text
    tables: int = 0
    code_blocks: int = 0
    children: list[Node] = Field(default_factory=list)

    @computed_field
    @property
    def child_ids(self) -> list[str]:
        return [child.node_id for child in self.children]

    @model_validator(mode="after")
    def _page_order(self) -> Node:
        if self.page_end < self.page_start:
            raise ValueError(f"{self.node_id}: page_end {self.page_end} < page_start {self.page_start}")
        return self

    def walk(self) -> Iterator[Node]:
        yield self
        for child in self.children:
            yield from child.walk()


class DocumentTree(BaseModel):
    model_config = ConfigDict(extra="ignore")

    document_id: str = Field(pattern=ID_PATTERN)
    title: str
    edition: str | None = None
    document_type: str
    page_count: int = Field(ge=1)
    content_ref: str | None = None   # text that precedes the first heading, if any
    children: list[Node] = Field(default_factory=list)

    def walk(self) -> Iterator[Node]:
        for child in self.children:
            yield from child.walk()
