# ingestion/processors/heading_extractor.py — which blocks are structural headings
#
# Evidence, in order of trust:
#   1. PDF bookmarks (outline), when the document has them: level, title, page.
#   2. Section numbering ("3.2.1", "Annex A", "A.1", "Chapter 2").
#   3. Typography: a heading is larger than the body text, or bold in the
#      heading font family. Docling's heading label alone is not enough (it
#      also tags "Examples:", "NOTES" and bold code lines as headings).
# Nothing is invented: a heading is always a block that exists in the text,
# or a bookmark the PDF author wrote. Rejected candidates stay in the content.

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace

from fpga_knowledge.models import Block, Heading, NodeType
from ingestion.processors.pdf_parser import ParsedDocument, font_family

_TITLE_START = "[A-Za-z('\"“‘]"                                   # letter, "(" or an opening quote: G.2.6 'U's ...
_NUMBER = re.compile(r"^(\d{1,3}(?:\.\d{1,3})*)\.?\s+(" + _TITLE_START + ".*)$")
_LETTER_NUMBER = re.compile(r"^([A-Z](?:\.\d{1,3})+)\.?\s+(" + _TITLE_START + ".*)$")   # A.1 Title
_LABEL = re.compile(r"^(Annex|Appendix|Appx\.|Chapter|Ch\.)\s*([A-Z]|\d{1,3})\b[\s:.—–-]*(.*)$", re.I)
_QUALIFIER = re.compile(r"^\((?:informative|normative)\)$", re.I)
_TOC_LEADER = re.compile(r"\.{4,}|(?:\. ){4,}")
_LABEL_TYPES = {"annex": NodeType.ANNEX, "appendix": NodeType.APPENDIX, "appx.": NodeType.APPENDIX,
                "chapter": NodeType.CHAPTER, "ch.": NodeType.CHAPTER}
_MAX_LEN = 200


@dataclass
class Classified:
    number: str | None
    node_type: NodeType | None   # None: unnumbered
    title: str
    level: int                   # numbering depth; 1 for labels and unnumbered


def classify(text: str, standard: bool) -> Classified:
    """Read a heading's structural identifier. `standard` selects clause/subclause
    naming (IEEE style) over section/subsection."""
    text = " ".join(text.split())
    if m := _LABEL.match(text):
        return Classified(m.group(2).upper(), _LABEL_TYPES[m.group(1).lower()], m.group(3).strip(), 1)
    if m := _NUMBER.match(text) or _LETTER_NUMBER.match(text):
        number, title = m.group(1), m.group(2).strip()
        depth = number.count(".") + 1
        top, sub = (NodeType.CLAUSE, NodeType.SUBCLAUSE) if standard else (NodeType.SECTION, NodeType.SUBSECTION)
        return Classified(number, top if depth == 1 and number[0].isdigit() else sub, title, depth)
    return Classified(None, None, text, 1)


def extract_headings(parsed: ParsedDocument, standard: bool) -> tuple[list[Heading], dict[str, int], list[str]]:
    """Return (headings in reading order, counters for the report, warnings).
    Blocks Docling tagged as headings but rejected here are demoted in place to
    text/code so their words stay in the section content."""
    blocks = parsed.blocks
    if parsed.toc:
        # "Larger than the body" is measured against running text: where tables and code
        # outweigh the prose, the document's most common size is smaller than its paragraphs.
        prose: Counter = Counter()
        for b in blocks:
            if b.kind in ("text", "list_item") and b.font_size:
                prose[b.font_size] += len(b.text)
        body = prose.most_common(1)[0][0] if prose else parsed.body_font_size
        headings, stats = _from_bookmarks(blocks, parsed.toc, standard, body)
        warnings = [f"bookmark not found in the text, section starts at its page: p{h.page} {h.title!r}"
                    for h in headings if h.span == 0]
    else:
        headings, stats, warnings = _from_layout(parsed, standard)
    _demote_unused(blocks, headings, stats)
    return headings, stats, warnings


# ── bookmark mode ───────────────────────────────────────────────────────────

def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _from_bookmarks(blocks, toc, standard, body_size: float = 0.0) -> tuple[list[Heading], dict[str, int]]:
    toc, unwrapped = _outline(toc, standard)
    headings: list[Heading] = []
    stats = {"bookmarks": len(toc), "bookmarks_located": 0, "outline_root_unwrapped": int(unwrapped),
             "numbers_kept_as_title": 0, "headings_split_from_merged_blocks": 0,
             "bookmarks_located_after_their_page": 0}
    cursor = 0
    numbered: list[tuple[int, str]] = []     # (level, number) of the numbered headings this one sits in
    latest: dict[int, str] = {}              # level -> the last number taken at that level in the open branch
    for k, (level, title, page) in enumerate(toc):
        found, span = _locate(blocks, cursor, page, title, standard, body_size)
        if span == 0 and k + 1 < len(toc):
            next_title, next_page = toc[k + 1][1], toc[k + 1][2]
            if _split_merged(blocks, cursor, page, title, next_title):
                stats["headings_split_from_merged_blocks"] += 1
                found, span = _locate(blocks, cursor, page, title, standard, body_size)
            elif _norm(next_title) != _norm(title):
                # A bookmark may point ahead of its heading (a first chapter bookmarked at the
                # title page): the heading is then printed before the next bookmark's. With a
                # next bookmark of the same title there is no telling the two apart.
                for later in range(page + 1, next_page + 1):
                    at, n = _locate(blocks, cursor, later, title, standard, body_size, headings_only=True)
                    if n and later == next_page:
                        after, m = _locate(blocks, cursor, next_page, next_title, standard, body_size)
                        n = 0 if m and after < at else n
                    if n:
                        found, span, page = at, n, later
                        stats["bookmarks_located_after_their_page"] += 1
                        break
        stats["bookmarks_located"] += span > 0
        c = classify(title, standard)
        if span and c.node_type in _LABEL_TYPES.values():
            found, span = _join_label(blocks, cursor, found, span, page, c)
        while numbered and numbered[-1][0] >= level:
            numbered.pop()
        for deeper in [lv for lv in latest if lv > level]:
            del latest[deeper]
        if c.number and c.node_type not in _LABEL_TYPES.values():
            # A section number continues the numbering around it: it extends the number of the
            # section it sits in ("3.1" in chapter 3), or, with no numbered section above it,
            # it starts at 0 or 1 or follows its predecessor. "7 Series Device Clocking" does
            # neither, so its 7 is a word of the title.
            before = latest.get(level)
            if numbered:
                fits = c.number.startswith(numbered[-1][1] + ".")
            elif c.number.isdigit():
                fits = c.number in ("0", "1") if before is None else before.isdigit() and int(c.number) == int(before) + 1
            else:
                fits = True
            if not fits:
                c = Classified(None, None, " ".join(title.split()), 1)
                stats["numbers_kept_as_title"] += 1
        if c.number:
            numbered.append((level, c.number))
            latest[level] = c.number
        node_type = c.node_type or (NodeType.SECTION if level == 1 else NodeType.SUBSECTION)
        headings.append(Heading(found, c.title or title, c.number, node_type, level, page, span))
        cursor = found + span
    # Top-level bookmarks ahead of chapter (clause, section) 1 are front matter: title page,
    # contents. Unnumbered chapters followed only by an appendix are not.
    first = next((i for i, h in enumerate(headings) if h.level == 1 and h.number), None)
    if first is not None and headings[first].number in ("0", "1") \
            and headings[first].node_type not in (NodeType.APPENDIX, NodeType.ANNEX):
        for h in headings[:first]:
            if h.level == 1 and h.number is None:
                h.node_type = NodeType.FRONT_MATTER
    return headings, stats


def _outline(toc, standard) -> tuple[list[tuple[int, str, int]], bool]:
    """Bookmarks as (level, title, page). An outline whose only top-level entry is the
    document itself (an unnumbered first bookmark that holds every other one) is one
    level too deep: the others move up, so the chapters are the top level and the
    title entry stays beside them."""
    if len(toc) > 1 and toc[0][0] == 1 and all(level > 1 for level, _, _ in toc[1:]) \
            and classify(toc[0][1], standard).number is None:
        return [toc[0]] + [(level - 1, title, page) for level, title, page in toc[1:]], True
    return list(toc), False


def _locate(blocks, cursor, page, title, standard: bool = False, body_size: float = 0.0,
            headings_only: bool = False) -> tuple[int, int]:
    """Find the block(s) on `page` that print the bookmark `title`.
    Returns (index, span); span 0 means not found, index then marks the first
    block of that page so the section still starts at the right place.
    `headings_only` leaves out blocks that are not set like a heading.

    A heading is printed as one of, in this order of preference:
      the bookmark title itself                     "Synthesis Methodology"
      the title without its label or number         "Ch. 2: Vivado Synthesis" printed "Vivado Synthesis"
      the title with a number the bookmark lacks    "Array types" printed "3.2.1 Array types"
    in one block or over consecutive blocks (a title set on several lines), and
    always as a whole: the words of a title also occur in list items, running text
    and cross-references. For the same reason blocks set like a heading (labelled
    one, bold, or larger than the body text) are tried before all others."""
    label = classify(title, standard)
    target, bare = _norm(title), _norm(label.title)

    def reads(i: int, wanted: str) -> int:
        """How many blocks from i on together print `wanted`; 0 if they do not."""
        text, span = "", 0
        while span < 4 and i + span < len(blocks) and blocks[i + span].page == page:
            n = _norm(blocks[i + span].text)
            if not n or len(blocks[i + span].text) >= _MAX_LEN or not wanted.startswith(text + n):
                return 0
            text, span = text + n, span + 1
            if text == wanted:
                return span
        return 0

    best = None
    for i in range(cursor, len(blocks)):
        b = blocks[i]
        if b.page > page:
            break
        if b.page != page:
            continue
        printed = classify(b.text, standard) if len(b.text) < _MAX_LEN else None
        if span := reads(i, target):
            form = 0
        elif label.number and printed and (printed.number, printed.node_type, _norm(printed.title)) \
                == (label.number, label.node_type, bare):
            form, span = 0, 1          # the same label written another way: "Ch. 3: X" printed "Chapter 3: X"
        elif label.number and len(bare) >= 4 and (span := reads(i, bare)):
            form = 1
        elif len(target) >= 4 and len(b.text) < _MAX_LEN and (c := classify(b.text, standard)).number \
                and _norm(c.title) == target:
            form, span = 2, 1
        else:
            continue
        plain = not (b.kind == "heading" or b.bold or b.font_size > body_size + 0.4)
        if (best is None or (plain, form) < best[0]) and not (plain and headings_only):
            best = ((plain, form), i, span)
    if best is None:
        return next((i for i in range(cursor, len(blocks)) if blocks[i].page >= page), len(blocks)), 0

    _, i, span = best
    prev = blocks[i - 1] if i > cursor else None                   # bare "Chapter 1" line above the title
    if prev and prev.page == page and (m := _LABEL.match(prev.text)) and not m.group(3).strip():
        return i - 1, span + 1
    return i, span


def _join_label(blocks, cursor, found, span, page, label: Classified) -> tuple[int, int]:
    """A chapter's label set apart from its title ("Chapter 3" at the right margin,
    the title at the left) belongs to the heading wherever the layout model put it
    in the reading order of that page, ahead of the title or behind it: it is moved
    directly in front of the title. So is a second block that holds the same label
    (the layout model may also read it as a small figure). Returns the heading's
    (index, span)."""
    j = cursor
    while j < len(blocks) and blocks[j].page <= page:
        m = _LABEL.match(" ".join(blocks[j].text.split()))
        if blocks[j].page == page and not found <= j < found + span and m and not m.group(3).strip() \
                and (_LABEL_TYPES[m.group(1).lower()], m.group(2).upper()) == (label.node_type, label.number):
            found -= j < found
            blocks.insert(found, blocks.pop(j))
            span += 1
            j = cursor          # indices moved: look through the page again
        else:
            j += 1
    return found, span


def _split_merged(blocks, cursor, page, title, next_title) -> bool:
    """The layout model sometimes joins a heading and the sub-heading printed right
    under it into one block ("Supported Attributes ASYNC_REG"). A block on the page
    that reads as this bookmark's title followed by the next bookmark's is cut in
    two, in place, so that each heading has a block of its own."""
    target, following = _norm(title), _norm(next_title)
    for i in range(cursor, len(blocks)):
        b = blocks[i]
        if b.page > page:
            break
        if b.page != page or len(b.text) >= _MAX_LEN or not target or not following:
            continue
        words = b.text.split()
        for m in range(1, len(words)):
            if _norm(" ".join(words[:m])) == target and _norm(" ".join(words[m:])).startswith(following):
                blocks[i:i + 1] = [replace(b, text=" ".join(words[:m]), alt_text=""),
                                   replace(b, text=" ".join(words[m:]), alt_text="")]
                return True
    return False


# ── layout mode (no bookmarks) ──────────────────────────────────────────────

def _from_layout(parsed: ParsedDocument, standard: bool) -> tuple[list[Heading], dict[str, int], list[str]]:
    blocks, body = parsed.blocks, parsed.body_font_size
    stats = Counter()

    def ok_text(b: Block) -> bool:
        return 0 < len(b.text) < _MAX_LEN and not _TOC_LEADER.search(b.text)

    def bigger(b: Block) -> bool:
        return b.font_size == 0 or b.font_size > body + 0.4      # 0 = font unknown (scan)

    # Pass 1: numbered candidates set larger than the body. They define the heading font family.
    candidates = {i: classify(b.text, standard) for i, b in enumerate(blocks)
                  if b.kind == "heading" or (b.kind in ("text", "list_item") and b.bold and b.font_size >= body)}
    stats["heading_candidates"] = sum(blocks[i].kind == "heading" for i in candidates)
    accepted: dict[int, Classified] = {i: c for i, c in candidates.items()
                                       if c.number and ok_text(blocks[i]) and bigger(blocks[i])}
    families = Counter(font_family(blocks[i].font) for i in accepted if blocks[i].font)
    heading_family = families.most_common(1)[0][0] if families else None

    def heading_font(b: Block) -> bool:
        """Bold at body size counts only in the heading family, when the document has one."""
        return b.bold and (heading_family in (None, parsed.body_font_family) or font_family(b.font) == heading_family)

    # Pass 2: numbered candidates at body size, bold in the heading font.
    for i, c in candidates.items():
        if i in accepted or not c.number or not ok_text(blocks[i]):
            continue
        if heading_font(blocks[i]):
            accepted[i] = c
            stats["headings_found_by_typography"] += blocks[i].kind != "heading"
        else:
            stats["headings_rejected_by_typography"] += 1

    # Pass 3: unnumbered headings, accepted only when set like a top-level heading.
    top_sizes = [blocks[i].font_size for i, c in accepted.items() if c.level == 1 and blocks[i].font_size]
    top_size = max(top_sizes) if top_sizes else None
    ranks = sorted({b.font_size for i, b in enumerate(blocks)
                    if b.kind == "heading" and i not in accepted and b.font_size and (bigger(b) or heading_font(b))}, reverse=True)
    for i, b in enumerate(blocks):
        if b.kind != "heading" or i in accepted or not ok_text(b) or sum(ch.isalpha() for ch in b.text) < 3:
            continue
        title = " ".join(b.text.split())
        if top_size is not None:
            if b.font_size >= top_size - 0.4:
                accepted[i] = Classified(None, None, title, 1)
        elif b.font_size == 0 or bigger(b) or heading_font(b):
            accepted[i] = Classified(None, None, title, ranks.index(b.font_size) + 1 if b.font_size else 1)

    headings = _assemble(blocks, accepted, stats)
    warnings = _unrecognised(parsed, headings, heading_family)
    return headings, dict(stats), warnings


def _assemble(blocks, accepted: dict[int, Classified], stats: Counter) -> list[Heading]:
    """Join multi-block titles ("Annex A" / "(informative)" / "Syntax summary"),
    then drop unnumbered headings that own nothing."""
    headings: list[Heading] = []
    seen_numbered = False
    for i in sorted(accepted):
        if headings and i < headings[-1].block_index + headings[-1].span:
            continue   # consumed as a continuation line
        c, span = accepted[i], 1
        title, qualifier = c.title, ""
        if c.node_type in _LABEL_TYPES.values() or c.number is None:
            while i + span < len(blocks) and span < 4 and blocks[i + span].page == blocks[i].page:
                nxt, follow = blocks[i + span], accepted.get(i + span)
                if _QUALIFIER.match(nxt.text.strip()):          # "(informative)"
                    qualifier = nxt.text.strip()
                elif follow and follow.number is None and (
                        not title or (c.number is None and nxt.font_size == blocks[i].font_size)):
                    title = f"{title} {follow.title}".strip()   # title line(s) of a label / wrapped title
                else:
                    break
                span += 1
                stats["headings_merged_lines"] += 1
        seen_numbered = seen_numbered or c.number is not None
        node_type = c.node_type or (NodeType.SECTION if seen_numbered else NodeType.FRONT_MATTER)
        headings.append(Heading(i, f"{qualifier} {title}".strip(), c.number, node_type, c.level, blocks[i].page, span))

    # An unnumbered heading immediately followed by a heading of the same or higher
    # rank owns nothing (e.g. the title repeated above clause 0): not a section.
    kept: list[Heading] = []
    for h, nxt in zip(headings, headings[1:] + [None]):
        if h.number is None and nxt is not None and nxt.block_index == h.block_index + h.span and nxt.level <= h.level:
            stats["headings_demoted_empty"] += 1
        else:
            kept.append(h)
    return kept


def _unrecognised(parsed: ParsedDocument, headings: list[Heading], heading_family: str | None) -> list[str]:
    """Heading-styled numbered lines of the PDF that did not become headings
    (e.g. swallowed into a table or code region by the layout model)."""
    numbers = {h.number for h in headings}
    out = []
    for page, text, size, bold, font in parsed.heading_like_lines:
        c = classify(text, True)
        if not c.number or c.number in numbers:
            continue
        if size > parsed.body_font_size + 0.4 or (heading_family and font_family(font) == heading_family):
            out.append(f"heading-styled line not recognised as a heading: p{page} {text[:80]!r}")
    return out


def _demote_unused(blocks, headings, stats) -> None:
    used = {h.block_index + k for h in headings for k in range(h.span)}
    demoted = 0
    for i, b in enumerate(blocks):
        if b.kind == "heading" and i not in used:
            if b.preformatted and b.alt_text:
                b.kind, b.text = "code", b.alt_text
            else:
                b.kind = "text"
            demoted += 1
    stats["headings_demoted_to_content"] = demoted
