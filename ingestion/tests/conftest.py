from __future__ import annotations

import pytest

from fpga_knowledge.config import Settings
from fpga_knowledge.models import Block, Heading, NodeType
from ingestion.processors.pdf_parser import ParsedDocument


def block(kind, text, page, *, size=10.0, bold=False, font="Times-Roman", y=100.0, **kw) -> Block:
    return Block(kind, text, page, bbox=(90.0, y, 520.0, y + 12.0), font_size=size, bold=bold, font=font, **kw)


def heading(text, page, *, size, font="Helvetica-Bold", y=60.0) -> Block:
    return block("heading", text, page, size=size, bold=True, font=font, y=y)


@pytest.fixture
def standard_blocks() -> list[Block]:
    """A miniature IEEE-style document as the parser would emit it."""
    return [
        block("text", "Copyright notice on the title page.", 1),
        heading("1. Design entities", 2, size=12),
        block("text", "A design entity shall have an interface. It may be described in blocks.", 2, y=80),
        heading("1.1 Entity declarations", 2, size=11, y=120),
        block("code", "entity_declaration ::=\n    entity identifier is", 2, y=140, preformatted=True),
        heading("Examples:", 2, size=10, font="Times-Italic", y=180),           # not a heading
        block("list_item", "— An entity declaration with ports only:", 2, y=200),
        heading("1.1.1 Entity header", 3, size=10),
        block("text", "The entity header declares objects.", 3, y=80),
        block("list_item", "1.1.2 Entity declarative part", 3, size=10, bold=True, font="Helvetica-Bold", y=100),  # missed by layout model
        block("text", "Items common to all design entities.", 3, y=120),
        heading("2. Subprograms", 4, size=12),
        block("table", "| Operator | Result |\n|---|---|\n| and | BOOLEAN |", 4, y=80),
        heading("Annex A", 5, size=14),
        block("text", "(informative)", 5, size=12, font="Helvetica", y=80),
        heading("Syntax summary", 5, size=14, y=100),
        block("text", "abstract_literal ::= decimal_literal", 5, y=120),
        heading("Index", 6, size=14),
        heading("B", 6, size=14, y=80),                                             # index letter, not a heading
        block("text", "bus, 4.3.1.2", 6, y=100),
    ]


@pytest.fixture
def parsed(standard_blocks) -> ParsedDocument:
    return ParsedDocument(
        sha256="0" * 64, page_count=6, parsed_page_count=6, parser_ok=True, pdf_metadata={"title": "Mini standard"},
        toc=[], blocks=standard_blocks, body_font_size=10.0, body_font_family="times",
        stats={"words_total": 1000, "words_claimed": 1000, "docling_table": 1},
    )


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(kb_output_dir=tmp_path / "kb", _env_file=None)


@pytest.fixture
def mini_headings() -> list[Heading]:
    return [
        Heading(0, "Overview", "1", NodeType.CLAUSE, 1, 1),
        Heading(2, "Scope", "1.1", NodeType.SUBCLAUSE, 2, 1),
        Heading(4, "Detail", "1.1.1", NodeType.SUBCLAUSE, 3, 2),
        Heading(6, "Types", "2", NodeType.CLAUSE, 1, 3),
        Heading(8, "(informative) Glossary", "A", NodeType.ANNEX, 1, 5, span=3),
    ]
