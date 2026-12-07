# ingestion/processors/pdf_parser.py — PDF -> ordered list of Blocks
#
# Two tools, one job each:
#   Docling   decides WHAT is on the page and WHERE: segmentation, labels
#             (heading / paragraph / list / code / table ...), reading order.
#   PyMuPDF   supplies the exact characters from the PDF text layer, plus page
#             count, bookmarks, typography and ruling lines.
#
# Docling's own text is not used when a text layer exists, because it rewrites
# characters (e.g. "NOTE—" becomes "NOTE-"), inserts spaces at font changes
# ("formal _generic_clause") and flattens code to one line.
#
# Every word of the text layer ends up in exactly one of three places:
#   stripped as page furniture | claimed by one block | reported as unclaimed
# so nothing can be dropped without showing up in the processing report.
#
# Everything runs locally. Docling is imported lazily: only parsing needs it.

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import unicodedata
import warnings
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from fpga_knowledge.models import Block

# Ligatures are expanded ("ﬁ" -> "fi"); whitespace is kept as it is in the PDF.
_FLAGS = pymupdf.TEXT_PRESERVE_WHITESPACE
_TOUCHING = 1.0   # points; word pieces closer than this were one word split at a font change
_ICON = 36.0      # points (half an inch); an empty picture no larger than this is an icon, not a figure
_BULLETS = ("•", "○", "◦", "●", "▪", "■", "·")
# "3.2.1 Title", "A.1 Title", "G.2.6 'U's ...": a numbered line as headings are written
_NUMBERED_LINE = re.compile(r"^(\d{1,3}(\.\d{1,3})*|[A-Z](\.\d{1,3})+)\.?\s+[A-Za-z('\"“‘]")

_KINDS = {
    "section_header": "heading", "title": "heading", "list_item": "list_item",
    "code": "code", "caption": "caption", "footnote": "footnote",
    "formula": "formula", "picture": "picture", "chart": "picture",
}

Word = tuple[float, float, float, float, str]   # x0, y0, x1, y1, text
Line = tuple[pymupdf.Rect, str, float, bool, str]  # rect, text, font size, bold, font name


@dataclass
class ParsedDocument:
    sha256: str
    page_count: int                      # pages in the PDF (PyMuPDF)
    parsed_page_count: int               # pages Docling returned
    parser_ok: bool                      # Docling reported full success
    pdf_metadata: dict[str, str]
    toc: list[tuple[int, str, int]]      # bookmarks: level, title, page
    blocks: list[Block]
    body_font_size: float
    body_font_family: str
    heading_like_lines: list[tuple[int, str, float, bool, str]] = field(default_factory=list)  # page, text, size, bold, font
    stats: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    unclaimed: dict[int, list[str]] = field(default_factory=dict)  # page -> words in no block


def parse_pdf(path: Path, cache_dir: Path | None = None, reuse_cache: bool = True) -> ParsedDocument:
    """Parse `path`. With `cache_dir`, the (slow) Docling result is stored there
    keyed by the file's hash and reused unless `reuse_cache` is False."""
    path = Path(path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    pdf = pymupdf.open(path)
    outline = [(level, title.strip(), page) for level, title, page, *_ in pdf.get_toc()]
    toc = [entry for entry in outline if 1 <= entry[2] <= pdf.page_count]   # a bookmark that opens a link has no page
    scanned = sum(1 for p in pdf if not p.get_text().strip() and p.get_images())

    lines = [_lines(page) for page in pdf]
    body_size, body_family = _body_font(lines)
    stats: Counter = Counter(pages_without_text_layer=scanned, bookmarks_without_a_page=len(outline) - len(toc))
    bands: list[list[tuple[float, float]]] = []     # per page: rows of its stripped header and footer
    stats.update(_strip_furniture(pdf, lines, stripped_rows=bands))
    pages = [_Page(page) for page in pdf]
    edges = _right_edges(pages)

    doc, messages, ok = _docling(pdf.tobytes(), sha, cache_dir, reuse_cache, ocr=scanned > 0)

    stats["furniture_docling_items"] = _claim_furniture(doc, pages)
    blocks: list[Block] = []
    for item, level in doc.iterate_items():
        if not item.prov:
            continue
        blocks += _block(item, level, doc, pdf, pages, lines, edges, stats)
    blocks, stats["furniture_blocks_beside_header_footer"] = _drop_header_footer_blocks(blocks, bands)
    blocks, stats["reading_order_fixes"] = _fix_reading_order(blocks)

    total = sum(len(p.words) for p in pages)
    unclaimed = {i + 1: [p.words[w][4] for w in sorted(p.free)] for i, p in enumerate(pages) if p.free}
    stats["words_total"] = total
    stats["words_claimed"] = total - sum(len(v) for v in unclaimed.values())
    return ParsedDocument(
        sha256=sha, page_count=pdf.page_count, parsed_page_count=len(doc.pages), parser_ok=ok,
        pdf_metadata={k: v for k, v in (pdf.metadata or {}).items() if v},
        toc=toc, blocks=blocks, body_font_size=body_size, body_font_family=body_family,
        heading_like_lines=_heading_like(lines, body_size),
        stats=dict(stats), warnings=[f"parser: {m}" for m in messages], unclaimed=unclaimed,
    )


# ── PyMuPDF: lines, furniture, words ────────────────────────────────────────

def _lines(page: pymupdf.Page) -> list[Line]:
    """Text runs of uniform font (PyMuPDF spans) with their style."""
    out: list[Line] = []
    for blk in page.get_text("dict", flags=_FLAGS)["blocks"]:
        for line in blk.get("lines", []):
            for span in line["spans"]:
                text = span["text"].strip()
                if text:
                    bold = bool(span["flags"] & 16) or "bold" in span["font"].lower()
                    out.append((pymupdf.Rect(span["bbox"]), text, round(span["size"], 1), bold, span["font"]))
    return out


def _body_font(lines: list[list[Line]]) -> tuple[float, str]:
    """Most common (size, family) by character count."""
    sizes: Counter = Counter()
    families: Counter = Counter()
    for page_lines in lines:
        for _, text, size, _, font in page_lines:
            sizes[size] += len(text)
            families[font_family(font)] += len(text)
    return (sizes.most_common(1)[0][0], families.most_common(1)[0][0]) if sizes else (0.0, "")


def font_family(font: str) -> str:
    """'ABCDEF+TimesNewRomanPS-BoldMT' -> 'timesnew': the family without style words."""
    name = re.sub(r"[^a-z]", "", font.split("+")[-1].lower())
    name = re.sub(r"bold|italic|oblique|regular|roman|light|medium|semi|black", "", name)
    return re.sub(r"(ps)?(mt)?$", "", name)


def _heading_like(lines: list[list[Line]], body_size: float) -> list[tuple[int, str, float, bool, str]]:
    """Numbered text runs set bold or larger than the body: what a reader would
    take for headings. The validator reports any that did not become one."""
    out = []
    for page_no, page_lines in enumerate(lines, start=1):
        for _, text, size, bold, font in page_lines:
            if (bold or size > body_size + 0.4) and _NUMBERED_LINE.match(text):
                out.append((page_no, text, size, bold, font))
    return out


def _strip_furniture(pdf: pymupdf.Document, lines: list[list[Line]], min_share: float = 0.3, zone: float = 0.12,
                     stripped_rows: list[list[tuple[float, float]]] | None = None) -> Counter:
    """Remove running headers/footers and margin line numbers from the page
    content, so they cannot be merged into body text. `stripped_rows`, when given,
    receives for each page the (top, bottom) heights of the header and footer lines
    stripped on it, and of those stripped on >= `min_share` of the pages of its
    size. Two narrow rules:
      header/footer  same text (digits wildcarded) at the same height, in the
                     top/bottom `zone` of the page, on >= `min_share` of pages
      margin number  a digits-only line lying wholly left of the text column,
                     in a document where >= `min_share` of the pages carry
                     such lines. Line numbering runs through a document; on a
                     few pages only, those digits are content (the first
                     column of a truth table set wider than the text) and stay.
    """
    def key(rect: pymupdf.Rect, text: str) -> tuple[str, int]:
        return re.sub(r"\d+", "#", text), round(rect.y0 / 4)

    def in_zone(rect: pymupdf.Rect, height: float) -> bool:
        return rect.y1 < height * zone or rect.y0 > height * (1 - zone)

    bands: Counter = Counter()
    left_edges: Counter = Counter()
    for page, page_lines in zip(pdf, lines):
        bands.update({key(r, t) for r, t, *_ in page_lines if in_zone(r, page.rect.height)})
        for r, t, *_ in page_lines:
            left_edges[round(r.x0)] += len(t)
    threshold = max(3, pdf.page_count * min_share)
    repeated = {k for k, n in bands.items() if n >= threshold}
    body_left = left_edges.most_common(1)[0][0] if left_edges else 0

    def furniture(page: pymupdf.Page, rect: pymupdf.Rect, text: str) -> str | None:
        if in_zone(rect, page.rect.height) and key(rect, text) in repeated:
            return "furniture_header_footer_lines"
        if text.isdigit() and rect.x1 < body_left:
            return "furniture_margin_numbers"
        return None

    line_numbers = sum(any(furniture(page, r, t) == "furniture_margin_numbers" for r, t, *_ in page_lines)
                       for page, page_lines in zip(pdf, lines)) >= pdf.page_count * min_share

    stats: Counter = Counter()
    rows_of: list[list[tuple[float, float]]] = []
    for page, page_lines in zip(pdf, lines):
        hit = False
        stripped: list[tuple[float, float]] = []
        for rect, text, *_ in page_lines:
            what = furniture(page, rect, text)
            if what == "furniture_margin_numbers" and not line_numbers:
                stats["margin_digits_kept_as_content"] += 1
                continue
            if what is None:
                continue
            if what == "furniture_header_footer_lines":
                stripped.append((rect.y0, rect.y1))
            stats[what] += 1
            page.add_redact_annot(rect, fill=False)
            hit = True
        rows_of.append(_merge_rows(stripped))
        if hit:
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=0)
    if stripped_rows is not None:
        # The header and footer sit at the same heights on every page of one size, also on
        # the pages whose own header text is not a repeated line (contents, an appendix).
        common: dict[tuple[int, int], Counter] = {}
        for page, rows in zip(pdf, rows_of):
            common.setdefault((round(page.rect.width), round(page.rect.height)), Counter()).update(
                (round(top / 4), round(bottom / 4)) for top, bottom in rows)
        for page, rows in zip(pdf, rows_of):
            shared = [(top * 4.0, bottom * 4.0) for (top, bottom), n
                      in common[(round(page.rect.width), round(page.rect.height))].items() if n >= threshold]
            stripped_rows.append(_merge_rows(rows + shared))
    return stats


def _merge_rows(rows: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Vertical spans (top, bottom), with overlapping ones joined."""
    merged: list[tuple[float, float]] = []
    for top, bottom in sorted(rows):
        if merged and top <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], bottom))
        else:
            merged.append((top, bottom))
    return merged


def _drop_header_footer_blocks(blocks: list[Block], bands: list[list[tuple[float, float]]],
                               tolerance: float = 2.0) -> tuple[list[Block], int]:
    """What else sits on the rows of a page's running header or footer belongs to it:
    the chapter title printed beside "Chapter 3:", a logo, a feedback button. A block
    whose vertical centre lies on rows stripped as header/footer on its own page is
    page furniture too; its words count as furniture, not as unclaimed text."""
    kept: list[Block] = []
    for block in blocks:
        centre = (block.bbox[1] + block.bbox[3]) / 2 if block.bbox else None
        rows = bands[block.page - 1] if block.page == block.page_end and block.page <= len(bands) else []
        if centre is None or not any(top - tolerance <= centre <= bottom + tolerance for top, bottom in rows):
            kept.append(block)
    return kept, len(blocks) - len(kept)


class _Page:
    """The words of one page and which of them are not yet claimed by a block."""

    def __init__(self, page: pymupdf.Page) -> None:
        self.words: list[Word] = [w[:5] for w in page.get_text("words", flags=_FLAGS)
                                  if w[4].strip()]   # a lone hair space is spacing, not a word
        self.free = set(range(len(self.words)))

    def claim(self, rect: pymupdf.Rect) -> list[list[Word]]:
        """Take the unclaimed words centred inside `rect`, grouped into rows."""
        hit = [i for i in self.free
               if rect.contains(((self.words[i][0] + self.words[i][2]) / 2,
                                 (self.words[i][1] + self.words[i][3]) / 2))]
        self.free.difference_update(hit)
        return _rows([self.words[i] for i in hit])

    def holds_words(self, rect: pymupdf.Rect) -> bool:
        """Does the text layer have words here, claimed or not: centred inside
        `rect`, or lying across most of it (a region cut out of a longer word)?"""
        for w in self.words:
            if rect.contains(((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)):
                return True
            shared = pymupdf.Rect(w[:4]) & rect
            if not shared.is_empty and shared.get_area() > 0.5 * rect.get_area():
                return True
        return False


def _rows(words: list[Word]) -> list[list[Word]]:
    """Group words into rows (same baseline), left to right. Pieces of one word
    that PyMuPDF split at a font change ("formal" + "_generic_clause", italic
    prefix in BNF) touch each other and are joined back; real spaces are wider."""
    rows: list[tuple[float, list[Word]]] = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        centre = (w[1] + w[3]) / 2
        if rows and abs(centre - rows[-1][0]) < 0.45 * (w[3] - w[1]):
            rows[-1][1].append(w)
        else:
            rows.append((centre, [w]))
    out = []
    for _, row in rows:
        joined: list[Word] = []
        for w in sorted(row, key=lambda w: w[0]):
            prev = joined[-1] if joined else None
            if prev and w[0] - prev[2] < _TOUCHING:
                joined[-1] = (prev[0], min(prev[1], w[1]), max(prev[2], w[2]), max(prev[3], w[3]), prev[4] + w[4])
            else:
                joined.append(w)
        out.append(joined)
    return out


def _right_edges(pages: list[_Page]) -> list[float]:
    """Right margin(s) that justified text is set to; empty for ragged-right text."""
    ends: Counter = Counter()
    for page in pages:
        for row in _rows(page.words):
            if len(row) >= 8:
                ends[round(row[-1][2])] += 1
    total = sum(ends.values())
    return [x for x, n in ends.most_common(4) if n >= 0.05 * total]


def _font_of(page_lines: list[Line], words: list[Word]) -> tuple[float, bool, str]:
    """(font size, bold, font name) of the first word; bold means the text is
    set in bold as a whole (>= 60% of its words). Blocks too long to be
    headings are never bold."""
    def line_of(word: Word) -> Line | None:
        point = ((word[0] + word[2]) / 2, (word[1] + word[3]) / 2)
        return next((ln for ln in page_lines if ln[0].contains(point)), None)

    first = line_of(words[0])
    size, font = (first[2], first[4]) if first else (0.0, "")
    if len(words) > 60:
        return size, False, font
    found = [ln for ln in map(line_of, words) if ln]
    return size, bool(found) and sum(ln[3] for ln in found) >= 0.6 * len(found), font


# ── rows -> text ────────────────────────────────────────────────────────────

def _prose(rows: list[list[Word]], stats: Counter) -> str:
    """Reflow rows into one paragraph. A hyphen that ends a row inside a word
    is a line-break hyphen and is removed when the next row continues in
    lower case; every other character is kept."""
    out = ""
    for row in rows:
        line = " ".join(w[4] for w in row)
        if out.endswith("-") and out[-2:-1].isalnum():
            if line[:1].islower():
                out = out[:-1]
                stats["line_break_hyphens_joined"] += 1
            out += line
        else:
            out += (" " if out else "") + line
    return out


def _layout(rows: list[list[Word]]) -> str:
    """Rows as preformatted text: line breaks, indentation and column gaps kept."""
    words = [w for row in rows for w in row]
    if not words:
        return ""
    char_w = sum(w[2] - w[0] for w in words) / max(1, sum(len(w[4]) for w in words))
    left = min(w[0] for w in words)
    lines = []
    for row in rows:
        line = " " * round((row[0][0] - left) / char_w) + row[0][4]
        for a, b in zip(row, row[1:]):
            line += " " * max(1, round((b[0] - a[2]) / char_w)) + b[4]
        lines.append(line)
    return "\n".join(lines)


def _is_preformatted(rows: list[list[Word]], edges: list[float]) -> bool:
    """In justified text every wrapped row ends at the right margin. A
    multi-row block where no row does is line-structured (code, BNF, an
    address ...) and must keep its line breaks."""
    if len(rows) < 2 or not edges:
        return False
    return not any(abs(row[-1][2] - e) <= 3 for row in rows[:-1] for e in edges)


def _monospaced(words: list[Word]) -> bool:
    """Is the text set in a fixed-width font? Then every word is as wide as its
    letter count says, whatever the letters; in a proportional font "ill" and
    "MMCM" differ widely. Text set like that is code and keeps its line breaks."""
    widths = sorted((w[2] - w[0]) / len(w[4]) for w in words if len(w[4]) >= 2)
    if len(widths) < 3 or sum(len(w[4]) for w in words) < 12:
        return False
    middle = widths[len(widths) // 2]
    return middle > 0 and (widths[-1] - widths[0]) <= 0.08 * middle


def _tokens(text: str) -> Counter:
    return Counter(re.findall(r"\w+", unicodedata.normalize("NFKC", text)))


# ── Docling item -> Block ───────────────────────────────────────────────────

def _rect(doc, prov) -> pymupdf.Rect:
    box = prov.bbox.to_top_left_origin(page_height=doc.pages[prov.page_no].size.height)
    return pymupdf.Rect(box.l - 1, box.t - 1, box.r + 1, box.b + 1)


def _claim_furniture(doc, pages: list[_Page]) -> int:
    """Page headers/footers Docling recognised itself: take their words out of
    the pool so they count as furniture, not as unclaimed text."""
    from docling_core.types.doc import ContentLayer

    count = 0
    for item, _ in doc.iterate_items(included_content_layers={ContentLayer.FURNITURE}):
        for prov in item.prov:
            count += bool(pages[prov.page_no - 1].claim(_rect(doc, prov)))
    return count


def _block(item, level, doc, pdf, pages, lines, edges, stats) -> list[Block]:
    """Blocks for one Docling item: normally one. A paragraph the layout model
    merged with a heading line ("... null array. 5.3.2.3 Predefined array types
    The predefined ...") is cut at every bold numbered row, so the heading
    becomes its own block and the extractor can judge it."""
    from docling_core.types.doc import TableItem

    label = item.label.value
    kind = "table" if isinstance(item, TableItem) else _KINDS.get(label, "text")
    stats[f"docling_{label}"] += 1

    rows: list[list[Word]] = []
    row_pages: list[int] = []
    rects = [(prov.page_no, _rect(doc, prov)) for prov in item.prov]
    for page_no, rect in rects:
        claimed = pages[page_no - 1].claim(rect)
        rows += claimed
        row_pages += [page_no] * len(claimed)
    page_no, rect = rects[0]
    if kind == "list_item" and rows and rows[0][0][4].startswith("--"):
        kind = "code"   # a comment line of a code example, not a bullet
        stats["list_items_kept_as_code"] += 1

    if kind == "picture" and not rows and max(rect.width, rect.height) <= _ICON:
        stats["pictures_skipped_as_icons"] += 1   # a note marker or bullet glyph: nothing a figure placeholder could stand for
        return []
    if kind == "table" or not rows:
        block = Block(kind=kind, text="", page=page_no, page_end=rects[-1][0], bbox=tuple(rect),
                      indent=max(0, level - 2) if kind == "list_item" else 0)
        if rows:
            block.font_size, block.bold, block.font = _font_of(lines[page_no - 1], [w for row in rows for w in row])
        elif kind != "picture" and any(pages[n - 1].holds_words(r) for n, r in rects):
            # The text layer has words here and none of them is free: an item drawn over a
            # table or figure whose block already holds them. Taking Docling's text would
            # print those words a second time. A heading is kept all the same: it has to
            # stay a block of its own to be found as a heading.
            if kind == "heading" and getattr(item, "text", ""):
                block.text = item.text
                stats["headings_kept_from_docling_text"] += 1
                return [block]
            stats["items_repeating_another_block_skipped"] += 1
            stats["tables_repeating_another_block_skipped"] += kind == "table"
            return []
        if kind == "table":
            ruled = any(pymupdf.Rect(d["rect"]).intersects(rect) for d in pdf[page_no - 1].get_drawings())
            markdown = item.export_to_markdown(doc) if ruled or not rows else ""
            if not rows and not _tokens(markdown):
                block.kind = "picture"   # a picture of a table (a screenshot): nothing to write as one
                stats["tables_without_text_kept_as_figures"] += 1
            elif markdown and (not rows or _tokens(_layout(rows)) == _tokens(markdown.replace("&#124;", "|"))):
                block.text = markdown
                stats["tables_as_markdown"] += 1
            else:  # no rules drawn (column-aligned code, BNF, contents ...), or Markdown would lose
                # words or print them twice (a cell spanning the columns is repeated in each)
                block.text, block.preformatted = _layout(rows), True
                stats["tables_as_aligned_text"] += 1
        elif stats["pages_without_text_layer"]:
            block.text = getattr(item, "text", "") or ""   # a document with scanned pages: Docling's OCR text
            stats["blocks_from_docling_text"] += bool(block.text)
        elif getattr(item, "text", ""):
            # Nothing was scanned, and the text layer has no words here: text that only Docling
            # places at this spot (a hidden metadata string on a title page), not text of the page.
            stats["items_outside_the_text_layer_skipped"] += 1
            return []
        if not block.text.strip() and block.kind != "picture":
            stats["empty_items_skipped"] += 1
            return []
        return [block]

    cuts = _heading_cuts(rows, row_pages, lines) if kind in ("text", "list_item", "code") else []
    if not cuts:
        return _from_rows(kind, rows, row_pages, tuple(rect), level, lines, edges, stats)
    stats["headings_split_from_text"] += len(cuts)
    out: list[Block] = []
    start = 0
    for cut in cuts:
        if cut > start:
            out += _from_rows(kind, rows[start:cut], row_pages[start:cut], None, level, lines, edges, stats)
        out += _from_rows("heading", rows[cut:cut + 1], row_pages[cut:cut + 1], None, level, lines, edges, stats)
        start = cut + 1
    if start < len(rows):
        out += _from_rows(kind, rows[start:], row_pages[start:], None, level, lines, edges, stats)
    return out


def _heading_cuts(rows: list[list[Word]], row_pages: list[int], lines: list[list[Line]]) -> list[int]:
    """Indices of rows that read as a heading on their own: a bold numbered line
    inside a multi-row text item."""
    if len(rows) < 2:
        return []
    return [i for i, row in enumerate(rows)
            if _NUMBERED_LINE.match(" ".join(w[4] for w in row)) and _font_of(lines[row_pages[i] - 1], row)[1]]


def _from_rows(kind: str, rows: list[list[Word]], row_pages: list[int], bbox: tuple | None,
               level: int, lines, edges, stats) -> list[Block]:
    """One text-like block from its rows. `bbox` None = the rows' own bounds."""
    words = [w for row in rows for w in row]
    if bbox is None:
        bbox = (min(w[0] for w in words), min(w[1] for w in words), max(w[2] for w in words), max(w[3] for w in words))
    block = Block(kind=kind, text="", page=row_pages[0], page_end=row_pages[-1], bbox=bbox,
                  indent=max(0, level - 2) if kind == "list_item" else 0)
    block.font_size, block.bold, block.font = _font_of(lines[row_pages[0] - 1], words)
    if kind == "list_item" and len(rows) > 1 and len(rows[1]) == 1 and rows[1][0][4] in _BULLETS:
        rows = [rows[1] + rows[0]] + rows[2:]              # a small bullet drawn low reads as a row after its line
    elif kind == "list_item" and len(rows[0]) > 1 and rows[0][-1][4] in _BULLETS:
        rows = [[rows[0][-1]] + rows[0][:-1]] + rows[1:]   # or as the last word of that line
    if kind in ("code", "picture"):
        block.text, block.preformatted = _layout(rows), True
    else:
        block.preformatted = _is_preformatted(rows, edges) or (kind == "text" and _monospaced(words))
        if kind == "text" and block.preformatted:
            block.kind, block.text = "code", _layout(rows)
            stats["text_kept_as_preformatted"] += 1
        else:
            block.text = _prose(rows, stats)
            block.alt_text = _layout(rows) if block.preformatted else ""
    if not block.text.strip() and kind != "picture":
        stats["empty_items_skipped"] += 1
        return []
    return [block]


def _fix_reading_order(blocks: list[Block]) -> tuple[list[Block], int]:
    """Docling emits a list's items together, ahead of blocks that sit between
    them, also when the list runs on to the next page. Move a block up past the
    blocks of later pages, and past same-page blocks it lies above in the same
    column (their x-ranges overlap)."""
    def above(a: Block, b: Block) -> bool:
        overlap = min(a.bbox[2], b.bbox[2]) - max(a.bbox[0], b.bbox[0])
        return a.bbox[3] <= b.bbox[1] + 2 and overlap > 0

    out: list[Block] = []
    moved = 0
    for block in blocks:
        i = len(out)
        while i and (out[i - 1].page > block.page
                     or (out[i - 1].page == block.page == block.page_end and above(block, out[i - 1]))):
            i -= 1
        moved += i != len(out)
        out.insert(i, block)
    return out, moved


# ── Docling conversion (cached) ─────────────────────────────────────────────

def _docling(pdf_bytes: bytes, sha: str, cache_dir: Path | None, reuse_cache: bool, ocr: bool):
    """Return (DoclingDocument, parser messages, fully_successful)."""
    from docling_core.types.doc import DoclingDocument

    cache = cache_dir / f"{sha[:16]}.docling.json" if cache_dir else None
    if cache and reuse_cache and cache.exists():
        saved = json.loads(cache.read_text(encoding="utf-8"))
        return DoclingDocument.model_validate(saved["document"]), saved["messages"], saved["ok"]

    from docling.datamodel.base_models import ConversionStatus, DocumentStream, InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions(do_ocr=ocr, do_table_structure=True)
    converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
    collector = _Collector()
    logging.getLogger().addHandler(collector)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = converter.convert(DocumentStream(name="document.pdf", stream=io.BytesIO(pdf_bytes)))
    finally:
        logging.getLogger().removeHandler(collector)

    messages = list(dict.fromkeys(
        collector.messages
        + [str(w.message) for w in caught if not issubclass(w.category, DeprecationWarning)]
        + [str(e) for e in result.errors]
    ))
    ok = result.status == ConversionStatus.SUCCESS
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"ok": ok, "messages": messages,
                                     "document": result.document.export_to_dict()}), encoding="utf-8")
    return result.document, messages, ok


class _Collector(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())
