# fpga_knowledge/models/document.py — in-memory shapes produced while parsing
#
# Block     one layout element in reading order (parser output, never stored)
# Heading   a block accepted as a structural heading

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from fpga_knowledge.models.hierarchy import NodeType

BlockKind = Literal[
    "heading", "text", "list_item", "code", "table", "caption", "footnote", "formula", "picture"
]


@dataclass
class Block:
    kind: BlockKind
    text: str
    page: int                    # 1-based PDF page the block starts on
    page_end: int = 0            # last page it touches (0 = same as page)
    bbox: tuple[float, float, float, float] | None = None  # x0, y0, x1, y1; origin top-left
    font_size: float = 0.0       # 0 = unknown (e.g. scanned page)
    bold: bool = False
    font: str = ""              # font name of the first word, e.g. 'Helvetica-Bold'
    indent: int = 0              # list nesting depth
    preformatted: bool = False   # line breaks/indentation are meaningful (code, BNF, aligned text)
    alt_text: str = ""           # layout-preserved text of a heading candidate, used if it is demoted

    def __post_init__(self) -> None:
        self.page_end = self.page_end or self.page


@dataclass
class Heading:
    block_index: int             # position of the heading in the block list
    title: str
    number: str | None           # "3.2.1", "A", "A.1", or None when unnumbered
    node_type: NodeType
    level: int                   # 1 = top level
    page: int
    span: int = 1                # blocks the heading occupies (0 = known from a bookmark, not found in the text)
