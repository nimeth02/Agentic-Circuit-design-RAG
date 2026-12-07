"""The PyMuPDF half of the parser, on a PDF generated here (no Docling)."""
import pymupdf
import pytest

from ingestion.processors import pdf_parser as pp


@pytest.fixture
def pdf():
    doc = pymupdf.open()
    for n in range(1, 7):
        page = doc.new_page(width=612, height=792)
        page.insert_text((88, 40), "IEEE Std 1076, 2000 Edition", fontsize=8)         # running header
        page.insert_text((367, 760), "Copyright 2000 IEEE. All rights reserved.", fontsize=8)
        page.insert_text((516, 760), str(n), fontsize=10)                              # page number
        for k, y in enumerate(range(100, 400, 60), start=1):
            page.insert_text((52, y), str(5 * k), fontsize=9)                          # margin line numbers
        page.insert_text((90, 100), f"1.{n} Heading on page {n}", fontname="hebo", fontsize=11)
        for y in range(130, 250, 14):
            page.insert_text((90, y), "Body text that shall stay. The design entity may be a 15 bit thing.", fontsize=10)
    return doc


def test_strip_furniture_removes_only_repeating_furniture(pdf):
    lines = [pp._lines(p) for p in pdf]
    stats = pp._strip_furniture(pdf, lines)
    assert stats["furniture_header_footer_lines"] == 6 * 3
    assert stats["furniture_margin_numbers"] == 6 * 5
    text = pdf[2].get_text()
    assert "Edition" not in text and "Copyright" not in text and "\n15\n" not in text
    assert "shall stay" in text and "15 bit thing" in text and "1.3 Heading" in text


def test_digits_left_of_the_text_on_a_few_pages_are_content_not_line_numbers():
    """Line numbering runs through a document. A truth table set wider than the text
    column, on two pages of twelve, keeps its first column of 0s and 1s."""
    doc = pymupdf.open()
    for n in range(1, 13):
        page = doc.new_page(width=612, height=792)
        for y in range(130, 250, 14):
            page.insert_text((90, y), "Body text that shall stay. The design entity may be a 15 bit thing.", fontsize=10)
        if n in (5, 9):
            for row, y in enumerate(range(300, 380, 20)):
                page.insert_text((60, y), str(row % 2), fontsize=10)       # inputs column, left of the body text
                page.insert_text((200, y), "No change", fontsize=10)
    lines = [pp._lines(p) for p in doc]
    stats = pp._strip_furniture(doc, lines)
    assert stats["furniture_margin_numbers"] == 0
    assert stats["margin_digits_kept_as_content"] == 2 * 4
    words = [w[4] for w in doc[4].get_text("words")]
    assert words.count("0") == 2 and words.count("1") == 2 and words.count("change") == 4


def test_strip_furniture_reports_the_header_and_footer_rows_of_each_page(pdf):
    bands: list = []
    pp._strip_furniture(pdf, [pp._lines(p) for p in pdf], stripped_rows=bands)
    assert len(bands) == 6 and all(len(rows) == 2 for rows in bands)
    (header_top, header_bottom), (footer_top, footer_bottom) = bands[0]
    assert 25 < header_top < header_bottom < 50 and 740 < footer_top < footer_bottom < 775


def test_blocks_on_the_rows_of_a_stripped_header_or_footer_are_furniture():
    from fpga_knowledge.models import Block

    bands = [[(24.0, 38.0), (748.0, 776.0)], []]          # page 1 has a running header and footer, page 2 has none
    logo = Block("picture", "", 1, bbox=(52, 25, 137, 47))
    chapter = Block("text", "Synthesis Attributes", 1, bbox=(463, 24, 559, 40))    # beside the stripped "Chapter 3:"
    title = Block("heading", "Synthesis Attributes", 1, bbox=(53, 143, 333, 183))
    button = Block("picture", "", 1, bbox=(434, 755, 523, 779))
    cover = Block("picture", "", 2, bbox=(52, 25, 137, 47))
    kept, dropped = pp._drop_header_footer_blocks([logo, chapter, title, button, cover], bands)
    assert kept == [title, cover] and dropped == 3


def _item(label, page_no, box, text=None):
    """What _block reads of a Docling item: label, provenance (page, box), text."""
    from types import SimpleNamespace

    bbox = SimpleNamespace(l=box[0], t=box[1], r=box[2], b=box[3])
    bbox.to_top_left_origin = lambda page_height: bbox
    fields = {"label": SimpleNamespace(value=label), "prov": [SimpleNamespace(page_no=page_no, bbox=bbox)]}
    if text is not None:
        fields["text"] = text
    return SimpleNamespace(**fields)


def _docling_doc(pages=6):
    from types import SimpleNamespace

    return SimpleNamespace(pages={n: SimpleNamespace(size=SimpleNamespace(height=792)) for n in range(1, pages + 1)})


def test_item_over_words_another_block_holds_is_not_printed_twice(pdf):
    """Docling may emit a text item on top of a table or figure whose block already took the words."""
    lines = [pp._lines(p) for p in pdf]
    pages = [pp._Page(p) for p in pdf]
    stats = pp.Counter()
    region = (88, 120, 520, 250)
    first = pp._block(_item("text", 1, region, "x"), 1, _docling_doc(), pdf, pages, lines, [], stats)
    again = pp._block(_item("text", 1, region, "Body text that shall stay."), 1, _docling_doc(), pdf, pages, lines, [], stats)
    assert len(first) == 1 and "shall stay" in first[0].text
    assert again == [] and stats["items_repeating_another_block_skipped"] == 1 and stats["blocks_from_docling_text"] == 0


def test_doclings_own_text_is_taken_only_in_a_document_with_scanned_pages():
    doc = pymupdf.open()
    doc.new_page(width=612, height=792)
    pages = [pp._Page(p) for p in doc]
    scan = pp.Counter(pages_without_text_layer=1)          # as parse_pdf counts them
    out = pp._block(_item("text", 1, (90, 100, 500, 120), "Scanned words"), 1, _docling_doc(1), doc, pages, [[]], [], scan)
    assert [b.text for b in out] == ["Scanned words"] and scan["blocks_from_docling_text"] == 1

    born_digital = pp.Counter(pages_without_text_layer=0)  # no scan: text the text layer does not have at this place
    out = pp._block(_item("text", 1, (436, 35, 438, 45), "{"), 1, _docling_doc(1), doc, pages, [[]], [], born_digital)
    assert out == [] and born_digital["items_outside_the_text_layer_skipped"] == 1


def test_heading_over_words_another_block_holds_stays_a_heading_block(pdf):
    lines, pages, stats = [pp._lines(p) for p in pdf], [pp._Page(p) for p in pdf], pp.Counter()
    region = (88, 85, 520, 105)                                   # the "1.1 Heading on page 1" line
    pp._block(_item("picture", 1, region), 1, _docling_doc(), pdf, pages, lines, [], stats)      # a figure region takes it
    kept = pp._block(_item("section_header", 1, region, "1.1 Heading on page 1"), 1, _docling_doc(), pdf, pages, lines, [], stats)
    assert [(b.kind, b.text) for b in kept] == [("heading", "1.1 Heading on page 1")]
    assert stats["headings_kept_from_docling_text"] == 1 and stats["items_repeating_another_block_skipped"] == 0


def test_text_set_in_a_fixed_width_font_is_code():
    def words(texts, char_width):
        out, x = [], 90.0
        for text, width in zip(texts, char_width):
            out.append((x, 100.0, x + width * len(text), 110.0, text))
            x += width * len(text) + 6
        return out

    listing = ["library", "IEEE;", "use", "IEEE.std_logic_1164.all;"]
    assert pp._monospaced(words(listing, [6.0] * 4))
    assert not pp._monospaced(words(listing, [5.1, 6.4, 5.6, 4.9]))           # proportional: widths per letter differ
    assert not pp._monospaced(words(["begin", "end"], [6.0, 6.0]))             # too little to tell


def test_blocks_of_a_later_page_do_not_come_before_blocks_of_an_earlier_one():
    """A list that runs on to the next page is emitted whole, ahead of the code between its items."""
    from fpga_knowledge.models import Block

    def at(kind, text, page, top, bottom):
        return Block(kind, text, page, bbox=(90, top, 500, bottom))

    labels = [at("text", "Verilog Syntax:", 1, 100, 110), at("text", "VHDL Syntax:", 1, 200, 210), at("text", "XDC Syntax:", 2, 100, 110)]
    code = [at("code", "(* use_dsp = \"yes\" *)", 1, 120, 180), at("code", "attribute use_dsp : string;", 1, 220, 260),
            at("code", "set_property use_dsp yes", 2, 120, 180)]
    ordered, moved = pp._fix_reading_order(labels + code)
    assert [b.text for b in ordered] == [labels[0].text, code[0].text, labels[1].text, code[1].text, labels[2].text, code[2].text]
    assert moved == 2


def test_bullet_placed_after_its_line_leads_the_list_item():
    rows = [[(103, 100, 140, 110, "Highly"), (144, 100, 190, 110, "portable"), (194, 100, 200, 110, "○")],
            [(103, 114, 130, 124, "code")]]
    [item] = pp._from_rows("list_item", rows, [1, 1], None, 3, [[]], [], pp.Counter())
    assert item.text == "○ Highly portable code"

    low = [[(118, 174, 150, 186, "Sourced"), (154, 174, 180, 186, "from")], [(104, 181, 109, 187, "○")],
           [(118, 190, 150, 202, "inputs")]]                        # the glyph sits lower than its line: a row of its own
    [item] = pp._from_rows("list_item", low, [1, 1, 1], None, 3, [[]], [], pp.Counter())
    assert item.text == "○ Sourced from inputs"


def test_header_and_footer_rows_are_kept_apart():
    assert pp._merge_rows([(748, 760), (20, 34), (752, 776), (80, 92)]) == [(20, 34), (80, 92), (748, 776)]
    from fpga_knowledge.models import Block

    between = Block("heading", "Overview", 1, bbox=(90, 49, 300, 63))          # between two stripped lines, on neither
    kept, dropped = pp._drop_header_footer_blocks([between], [[(20, 34), (80, 92)]])
    assert kept == [between] and dropped == 0


def test_line_numbers_are_stripped_in_a_two_page_listing_too():
    doc = pymupdf.open()
    for _ in range(2):
        page = doc.new_page(width=612, height=792)
        for k, y in enumerate(range(130, 250, 14), start=1):
            page.insert_text((52, y), str(k), fontsize=9)
            page.insert_text((90, y), "signal count : unsigned(7 downto 0);", fontsize=10)
    stats = pp._strip_furniture(doc, [pp._lines(p) for p in doc])
    assert stats["furniture_margin_numbers"] == 2 * 9 and stats["margin_digits_kept_as_content"] == 0


def test_picture_of_a_table_stays_as_a_figure():
    """A screenshot the layout model labels "table" has no words to write as one."""
    from docling_core.types.doc import (BoundingBox, CoordOrigin, DoclingDocument, ProvenanceItem, Size, TableData,
                                        TableItem)

    doc = pymupdf.open()
    doc.new_page(width=612, height=792)
    parsed = DoclingDocument(name="screenshot")
    parsed.add_page(page_no=1, size=Size(width=612, height=792))
    box = BoundingBox(l=100, t=300, r=400, b=380, coord_origin=CoordOrigin.TOPLEFT)
    item = TableItem(self_ref="#/tables/0", data=TableData(), prov=[ProvenanceItem(page_no=1, bbox=box, charspan=(0, 0))])
    stats = pp.Counter()
    out = pp._block(item, 1, parsed, doc, [pp._Page(p) for p in doc], [[]], [], stats)
    assert [b.kind for b in out] == ["picture"] and stats["tables_without_text_kept_as_figures"] == 1


def test_small_empty_picture_is_an_icon_not_a_figure():
    doc = pymupdf.open()
    doc.new_page(width=612, height=792)
    pages, stats = [pp._Page(p) for p in doc], pp.Counter()
    icon = pp._block(_item("picture", 1, (93, 644, 112, 664)), 1, _docling_doc(1), doc, pages, [[]], [], stats)
    figure = pp._block(_item("picture", 1, (130, 454, 517, 700)), 1, _docling_doc(1), doc, pages, [[]], [], stats)
    assert icon == [] and stats["pictures_skipped_as_icons"] == 1
    assert [b.kind for b in figure] == ["picture"]


def test_body_font_and_heading_like_lines(pdf):
    lines = [pp._lines(p) for p in pdf]
    size, family = pp._body_font(lines)
    assert size == 10.0 and family == "helvetica"     # PyMuPDF base-14 'helv' / 'hebo' are both Helvetica
    assert [t for _, t, *_ in pp._heading_like(lines, size)][:2] == ["1.1 Heading on page 1", "1.2 Heading on page 2"]
    assert pp.font_family("ABCDEF+TimesNewRomanPS-BoldMT") == pp.font_family("TimesNewRomanPSMT") == "timesnew"


def test_rows_prose_and_layout():
    words = [(100, 50, 130, 60, "entity"), (134, 50, 150, 60, "E"), (100, 70, 110, 60 + 20, "is"),
             (160, 70, 200, 80, "port"), (100, 90, 150, 100, "abs-"), (100, 110, 160, 120, "traction")]
    rows = pp._rows(words)
    assert [[w[4] for w in r] for r in rows] == [["entity", "E"], ["is", "port"], ["abs-"], ["traction"]]
    stats = pp.Counter()
    assert pp._prose(rows, stats) == "entity E is port abstraction" and stats["line_break_hyphens_joined"] == 1
    assert pp._layout(rows).splitlines()[1].startswith("is")


def test_rows_join_word_pieces_split_at_font_change():
    rows = pp._rows([(100, 50, 130, 60, "formal"), (130.3, 50, 190, 60, "_generic_clause"), (195, 50, 200, 60, "]")])
    assert [w[4] for w in rows[0]] == ["formal_generic_clause", "]"]


def test_preformatted_detection_uses_justified_right_edge():
    edges = [520.0]
    para = [[(90, 0, 300, 10, "a"), (305, 0, 520, 10, "b")], [(90, 12, 200, 22, "c")]]
    code = [[(90, 0, 300, 10, "a")], [(110, 12, 200, 22, "b")]]
    assert not pp._is_preformatted(para, edges)
    assert pp._is_preformatted(code, edges)
    assert not pp._is_preformatted(code, [])            # ragged-right document: no evidence, no claim


def test_reading_order_fix_moves_block_above_same_column_predecessors():
    from fpga_knowledge.models import Block
    li1 = Block("list_item", "a", 1, bbox=(100, 100, 500, 110))
    li2 = Block("list_item", "b", 1, bbox=(100, 200, 500, 210))
    code = Block("code", "c", 1, bbox=(120, 130, 400, 180))
    other_col = Block("text", "d", 1, bbox=(550, 50, 600, 60))
    ordered, moved = pp._fix_reading_order([li1, li2, code, other_col])
    assert [b.text for b in ordered] == ["a", "c", "b", "d"] and moved == 1


def test_bold_numbered_row_inside_paragraph_is_a_cut():
    import pymupdf
    from ingestion.processors.pdf_parser import _heading_cuts, _from_rows
    from collections import Counter

    def word(x0, y0, text):
        return (x0, y0, x0 + 6 * len(text), y0 + 10, text)

    rows = [[word(72, 100, "arrays."), word(120, 100, "Rather,")],
            [word(72, 114, "5.3.2.3"), word(120, 114, "Predefined"), word(190, 114, "array"), word(230, 114, "types")],
            [word(72, 128, "The"), word(100, 128, "predefined")]]
    bold = {"5.3.2.3", "Predefined", "array", "types"}
    page_lines = [(pymupdf.Rect(w[:4]), w[4], 10.0, w[4] in bold, "Arial-BoldMT" if w[4] in bold else "Times")
                  for row in rows for w in row]
    assert _heading_cuts(rows, [1, 1, 1], [page_lines]) == [1]
    [block] = _from_rows("heading", rows[1:2], [1], None, 1, [page_lines], [], Counter())
    assert block.kind == "heading" and block.text == "5.3.2.3 Predefined array types" and block.bold
