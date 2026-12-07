# ingestion/processors/content_extractor.py — blocks -> per-section Markdown
#
# A section file holds the original extracted text of ONE node (not its
# children), with page markers, so wording, numbering and page references
# stay traceable. Nothing is paraphrased; Markdown is only used for structure
# (one heading line, list bullets, code fences, tables).

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from fpga_knowledge.models import Block, Heading

SOURCE_MARKER = "extracted_source"   # front-matter value that marks verbatim PDF text
_CODE_GAP = 20.0                     # points; nearer code blocks are one listing


@dataclass
class Rendered:
    markdown: str
    chars: int = 0
    tables: int = 0
    code_blocks: int = 0
    pages: list[int] = field(default_factory=list)


def split_sections(blocks: list[Block], headings: list[Heading]) -> tuple[list[Block], list[list[Block]]]:
    """Return (blocks before the first heading, own blocks of each heading)."""
    if not headings:
        return blocks, []
    starts = [h.block_index for h in headings] + [len(blocks)]
    bodies = [blocks[h.block_index + h.span: starts[i + 1]] for i, h in enumerate(headings)]
    return blocks[: starts[0]], bodies


def own_end_page(heading: Heading, body: list[Block]) -> int:
    return max([heading.page] + [b.page_end for b in body])


def render_section(front_matter: dict, heading_line: str | None, body: list[Block]) -> Rendered:
    out = Rendered(markdown="")
    parts = [_front_matter({**front_matter, "content_type": SOURCE_MARKER})]
    if heading_line:
        parts.append(f"# {heading_line}")
    page = None
    for block in _merge_code(body):
        if block.page != page:
            page = block.page
            parts.append(f"<!-- page {page} -->")
            out.pages.append(page)
        parts.append(_render(block))
        out.chars += len(block.text)
        out.tables += block.kind == "table"
        out.code_blocks += block.kind == "code"
    out.markdown = "\n\n".join(parts).rstrip() + "\n"
    return out


# ── helpers ─────────────────────────────────────────────────────────────────

def _front_matter(fields: dict) -> str:
    lines = [f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in fields.items() if value is not None]
    return "---\n" + "\n".join(lines) + "\n---"


def _merge_code(body: list[Block]) -> list[Block]:
    """Consecutive code blocks that sit close together on one page are one
    listing (the layout model splits listings at comment lines and blank lines)."""
    merged: list[Block] = []
    for block in body:
        prev = merged[-1] if merged else None
        if (prev and prev.kind == block.kind == "code" and prev.page_end == block.page
                and prev.bbox and block.bbox and 0 <= block.bbox[1] - prev.bbox[3] < _CODE_GAP):
            indent = " " * max(0, round((block.bbox[0] - prev.bbox[0]) / 5))
            text = "\n".join(indent + line for line in block.text.splitlines())
            merged[-1] = Block("code", prev.text + "\n" + text, prev.page, block.page_end,
                               (min(prev.bbox[0], block.bbox[0]), prev.bbox[1], max(prev.bbox[2], block.bbox[2]), block.bbox[3]),
                               preformatted=True)
        else:
            merged.append(block)
    return merged


def _fence(text: str) -> str:
    fence = "`" * max(3, max((len(m) for m in re.findall(r"`+", text)), default=0) + 1)
    return f"{fence}\n{text}\n{fence}"


def _render(block: Block) -> str:
    if block.kind == "code":
        return _fence(block.text)
    if block.kind == "table":
        return _fence(block.text) if block.preformatted else block.text
    if block.kind == "list_item":
        text = re.sub(r"^[—–•○◦●·▪■-]\s*", "", block.text, count=1)
        return "  " * block.indent + "- " + text
    if block.kind == "picture":
        note = f"<!-- figure on page {block.page}: image content not extracted -->"
        return note + ("\n\n" + _fence(block.text) if block.text.strip() else "")
    if block.kind == "footnote":
        return f"[footnote] {block.text}"
    return block.text
