from fpga_knowledge.models import NodeType
from ingestion.processors.heading_extractor import classify, extract_headings


def test_classify_numbering_styles():
    assert classify("3.2.1 Array types", True).number == "3.2.1"
    assert classify("3.2.1 Array types", True).node_type is NodeType.SUBCLAUSE
    assert classify("4. Declarations", True).node_type is NodeType.CLAUSE
    assert classify("4 Declarations", False).node_type is NodeType.SECTION
    c = classify("Annex B (informative) Glossary", True)
    assert (c.number, c.node_type, c.title) == ("B", NodeType.ANNEX, "(informative) Glossary")
    assert classify("Ch. 2: Vivado Synthesis", False).node_type is NodeType.CHAPTER
    assert classify("A.1 Overview", True).number == "A.1"
    assert classify("2000 Edition", True).number is None          # a year is not a clause
    assert classify("3.14159 approximately", True).number is None  # a value is not a clause
    assert classify("Introduction", True).number is None


def test_layout_mode_recovers_numbered_headings_and_rejects_false_ones(parsed):
    headings, stats, warnings = extract_headings(parsed, standard=True)
    numbers = [h.number for h in headings]
    assert numbers == ["1", "1.1", "1.1.1", "1.1.2", "2", "A", None]
    titles = {h.number: h.title for h in headings}
    assert titles["A"] == "(informative) Syntax summary"
    assert headings[-1].title == "Index"
    assert headings[-1].node_type is NodeType.SECTION
    assert stats["headings_found_by_typography"] == 1            # 1.1.2 came back via bold + heading font
    assert stats["headings_demoted_to_content"] == 2             # "Examples:" and "B"
    assert warnings == []
    # demoted candidates stay in the content as text
    assert parsed.blocks[5].kind == "text" and parsed.blocks[5].text == "Examples:"
    assert parsed.blocks[18].kind == "text"


def test_annex_title_spans_three_blocks(parsed):
    headings, _, _ = extract_headings(parsed, standard=True)
    annex = next(h for h in headings if h.number == "A")
    assert annex.span == 3 and annex.level == 1


def test_heading_styled_line_not_recognised_is_reported(parsed):
    parsed.heading_like_lines = [(4, "2.1 Missing subclause", 10.0, True, "Helvetica-Bold")]
    _, _, warnings = extract_headings(parsed, standard=True)
    assert len(warnings) == 1 and "2.1 Missing subclause" in warnings[0]


def test_bookmark_mode_uses_outline_levels(parsed):
    parsed.toc = [(1, "Design entities", 2), (2, "Entity declarations", 2), (1, "Subprograms", 4), (1, "Not in text", 5)]
    headings, stats, warnings = extract_headings(parsed, standard=False)
    assert [(h.level, h.span) for h in headings] == [(1, 1), (2, 1), (1, 1), (1, 0)]
    assert headings[0].block_index == 1 and headings[1].block_index == 3
    assert stats["bookmarks_located"] == 3
    assert "Not in text" in warnings[0]
    assert all(b.kind != "heading" or i in (1, 3, 11) for i, b in enumerate(parsed.blocks))  # rest demoted


def _guide(toc, blocks, body=10.0):
    """A document read through its bookmarks, as the parser would hand it over."""
    from ingestion.processors.pdf_parser import ParsedDocument

    return ParsedDocument(sha256="0" * 64, page_count=4, parsed_page_count=4, parser_ok=True, pdf_metadata={},
                          toc=toc, blocks=blocks, body_font_size=body, body_font_family="lato")


def test_bookmark_is_matched_to_a_whole_title_not_to_text_that_shares_its_words():
    from ingestion.tests.conftest import block, heading

    blocks = [heading("Multiply-Add and Multiply-Accumulate", 1, size=14),
              block("list_item", "• Multiply-Add", 1, size=11, y=120),                    # begins like the third title
              block("list_item", "• registers", 1, size=11, y=140),                       # ends like the second
              block("text", "All procedural statements sit inside modules", 1, size=11, y=150),   # ends with the fourth
              heading("Net and Registers", 1, size=14, y=160),
              heading("Multiply-Add and Multiply-Accumulate Implementation", 1, size=14, y=200),
              heading("Modules", 1, size=14, y=240)]
    toc = [(1, "Multiply-Add and Multiply-Accumulate", 1), (2, "Net and Registers", 1),
           (2, "Multiply-Add and Multiply-Accumulate Implementation", 1), (2, "Modules", 1)]
    headings, _, warnings = extract_headings(_guide(toc, blocks, body=11.0), standard=False)
    assert [h.block_index for h in headings] == [0, 4, 5, 6] and warnings == []


def test_bookmark_prefers_the_block_set_like_a_heading():
    from ingestion.tests.conftest import block, heading

    blocks = [block("text", "Timing Exceptions", 1, size=10, y=24),          # same words in small type above the title
              heading("Chapter 5", 1, size=20, y=80),
              heading("Timing Exceptions", 1, size=28, y=140),
              heading("About Timing Exceptions", 1, size=21, y=220)]
    toc = [(1, "Ch. 5: Timing Exceptions", 1), (2, "About Timing Exceptions", 1)]
    headings, _, _ = extract_headings(_guide(toc, blocks, body=11.0), standard=False)
    assert [(h.block_index, h.span) for h in headings] == [(1, 2), (3, 1)]


def test_chapter_label_printed_after_the_title_belongs_to_the_chapter_heading():
    from ingestion.tests.conftest import heading

    blocks = [heading("Synthesis Attributes", 1, size=28), heading("Chapter 3", 1, size=20, y=80),
              heading("Introduction", 1, size=21, y=220)]
    toc = [(1, "Ch. 3: Synthesis Attributes", 1), (2, "Introduction", 1)]
    headings, _, _ = extract_headings(_guide(toc, blocks, body=11.0), standard=False)
    assert [(h.block_index, h.span) for h in headings] == [(0, 2), (2, 1)]


def test_chapter_label_read_late_on_the_page_is_moved_in_front_of_the_title():
    from ingestion.tests.conftest import block, heading

    blocks = [heading("Introduction", 1, size=28, y=140), block("text", "This chapter introduces the guide.", 1, size=11, y=200),
              heading("Navigating Content by Design Process", 1, size=21, y=260),
              heading("Chapter 1", 1, size=20, y=80),                       # printed above the title, read last
              block("text", "Documentation is organized around design processes.", 1, size=11, y=300)]
    toc = [(1, "Ch. 1: Introduction", 1), (2, "Navigating Content by Design Process", 1)]
    parsed = _guide(toc, blocks, body=11.0)
    headings, _, _ = extract_headings(parsed, standard=False)
    assert [b.text for b in parsed.blocks[:2]] == ["Chapter 1", "Introduction"]
    assert [(h.block_index, h.span) for h in headings] == [(0, 2), (3, 1)]
    assert [b.text for b in parsed.blocks[4:]] == ["Documentation is organized around design processes."]


def test_bookmark_pointing_ahead_of_its_heading_is_found_on_a_following_page():
    from ingestion.tests.conftest import block, heading

    blocks = [heading("UltraScale Architecture Libraries Guide", 1, size=32),      # the title page the bookmark points at
              heading("Chapter 1: Introduction", 2, size=28), block("text", "This guide contains ...", 2, size=11, y=120),
              block("text", "Navigating Content by Design Process", 2, size=11, y=140),    # a mention, not the heading
              heading("Navigating Content by Design Process", 3, size=21),
              heading("Chapter 2: Macros", 4, size=28)]
    toc = [(1, "Chapter 1: Introduction", 1), (2, "Navigating Content by Design Process", 3), (1, "Chapter 2: Macros", 4)]
    headings, stats, warnings = extract_headings(_guide(toc, blocks, body=11.0), standard=False)
    assert [(h.block_index, h.span, h.page) for h in headings] == [(1, 1, 2), (4, 1, 3), (5, 1, 4)]
    assert stats["bookmarks_located_after_their_page"] == 1 and warnings == []


def test_unreadable_heading_does_not_take_the_same_titled_heading_of_the_next_bookmark():
    from ingestion.tests.conftest import block, heading

    blocks = [heading("TIMING-1", 1, size=17), block("text", "The first Description heading is not readable.", 1, size=11, y=120),
              heading("TIMING-2", 2, size=17), heading("Description", 2, size=14, y=120)]
    toc = [(1, "TIMING-1", 1), (2, "Description", 1), (1, "TIMING-2", 2), (2, "Description", 2)]
    headings, stats, warnings = extract_headings(_guide(toc, blocks, body=11.0), standard=False)
    assert [(h.block_index, h.span) for h in headings] == [(0, 1), (1, 0), (2, 1), (3, 1)]   # one miss, no cascade
    assert stats["bookmarks_located"] == 3 and len(warnings) == 1


def test_unnumbered_chapters_before_an_appendix_are_not_front_matter():
    from ingestion.tests.conftest import heading

    blocks = [heading("Introduction", 1, size=28), heading("Design Flow", 2, size=28),
              heading("Appendix A: Resources", 3, size=28)]
    toc = [(1, "Introduction", 1), (1, "Design Flow", 2), (1, "Appx. A: Resources", 3)]
    headings, _, warnings = extract_headings(_guide(toc, blocks, body=11.0), standard=False)
    assert [h.node_type.value for h in headings] == ["section", "section", "appendix"] and warnings == []
    assert headings[2].block_index == 2                    # "Appx. A: X" printed in one block as "Appendix A: X"


def test_a_lone_leading_number_is_a_section_number_only_in_sequence():
    from ingestion.tests.conftest import heading

    blocks = [heading("Clocking", 1, size=28), heading("7 Series Device Clocking", 1, size=21, y=120),
              heading("1 Overview", 2, size=28), heading("2 Scope", 2, size=28, y=120)]
    toc = [(1, "Clocking", 1), (2, "7 Series Device Clocking", 1), (1, "1 Overview", 2), (1, "2 Scope", 2)]
    headings, stats, _ = extract_headings(_guide(toc, blocks, body=11.0), standard=False)
    assert [h.number for h in headings] == [None, None, "1", "2"] and headings[1].title == "7 Series Device Clocking"
    assert stats["numbers_kept_as_title"] == 1


def test_chapter_label_ahead_of_the_title_with_a_block_between_is_joined_too():
    from ingestion.tests.conftest import block, heading

    blocks = [heading("Chapter 3", 1, size=20, y=80), block("picture", "", 1, y=100),
              heading("Synthesis Attributes", 1, size=28, y=140)]
    parsed = _guide([(1, "Ch. 3: Synthesis Attributes", 1)], blocks, body=11.0)
    headings, _, _ = extract_headings(parsed, standard=False)
    assert [b.text for b in parsed.blocks] == ["", "Chapter 3", "Synthesis Attributes"]
    assert [(h.block_index, h.span) for h in headings] == [(1, 2)]


def test_bookmark_mode_cuts_a_block_that_holds_two_headings():
    from ingestion.tests.conftest import block, heading

    blocks = [heading("Supported Attributes ASYNC_REG", 1, size=21),
              block("text", "The ASYNC_REG is an attribute.", 1, size=11, y=120)]
    toc = [(1, "Supported Attributes", 1), (2, "ASYNC_REG", 1)]
    parsed = _guide(toc, blocks, body=11.0)
    headings, stats, warnings = extract_headings(parsed, standard=False)
    assert [b.text for b in parsed.blocks[:2]] == ["Supported Attributes", "ASYNC_REG"]
    assert [(h.block_index, h.span) for h in headings] == [(0, 1), (1, 1)]
    assert stats["headings_split_from_merged_blocks"] == 1 and warnings == []


def test_classify_reads_abbreviated_appendix_label():
    c = classify("Appx. A: Additional Resources and Legal Notices", False)
    assert (c.number, c.node_type, c.title) == ("A", NodeType.APPENDIX, "Additional Resources and Legal Notices")


def test_bookmark_mode_unwraps_an_outline_whose_only_root_is_the_document():
    from ingestion.tests.conftest import block

    blocks = [
        block("text", "Vivado Design Suite User Guide", 1), block("text", "Synthesis", 1, y=120),
        block("text", "Table of Contents", 2), block("text", "Chapter 1: Introduction 3", 2, y=120),
        block("text", "Chapter 1", 3), block("text", "Introduction", 3, y=120), block("text", "Body.", 3, y=140),
        block("text", "Synthesis Methodology", 3, y=160), block("text", "More body.", 3, y=180),
        block("text", "Appendix A", 4), block("text", "Additional Resources and Legal Notices", 4, y=120),
    ]
    toc = [(1, "Vivado Design Suite User Guide", 1), (2, "Table of Contents", 2), (2, "Ch. 1: Introduction", 3),
           (3, "Synthesis Methodology", 3), (2, "Appx. A: Additional Resources and Legal Notices", 4)]
    headings, stats, warnings = extract_headings(_guide(toc, blocks), standard=False)
    assert [(h.level, h.number, h.node_type.value, h.title) for h in headings] == [
        (1, None, "front_matter", "Vivado Design Suite User Guide"),     # the title page, beside the chapters
        (1, None, "front_matter", "Table of Contents"),
        (1, "1", "chapter", "Introduction"),
        (2, None, "subsection", "Synthesis Methodology"),
        (1, "A", "appendix", "Additional Resources and Legal Notices"),
    ]
    assert [(h.block_index, h.span) for h in headings] == [(0, 1), (2, 1), (4, 2), (7, 1), (9, 2)]
    assert stats["outline_root_unwrapped"] == 1 and stats["bookmarks_located"] == 5 and warnings == []


def test_bookmark_mode_keeps_an_outline_with_several_roots_as_it_is():
    from ingestion.tests.conftest import block

    blocks = [block("text", "Chapter 1", 1), block("text", "Introduction", 1, y=120),
              block("text", "XPM_CDC_GRAY", 2), block("text", "Chapter 2", 3), block("text", "Design Elements", 3, y=120)]
    toc = [(1, "Chapter 1: Introduction", 1), (2, "XPM_CDC_GRAY", 2), (1, "Chapter 2: Design Elements", 3)]
    headings, stats, _ = extract_headings(_guide(toc, blocks), standard=False)
    assert [(h.level, h.number, h.node_type.value) for h in headings] == [
        (1, "1", "chapter"), (2, None, "subsection"), (1, "2", "chapter")]
    assert stats["outline_root_unwrapped"] == 0


def test_bookmark_mode_takes_a_leading_number_as_a_section_number_only_where_the_outline_agrees():
    from ingestion.tests.conftest import block

    blocks = [block("text", "Chapter 3", 1), block("text", "Design Creation with RTL", 1, y=120),
              block("text", "3.1 Clocking Guidelines", 1, y=140), block("text", "7 Series Device Clocking", 2),
              block("text", "Body.", 2, y=120)]
    toc = [(1, "Ch. 3: Design Creation with RTL", 1), (2, "3.1 Clocking Guidelines", 1), (3, "7 Series Device Clocking", 2)]
    headings, stats, _ = extract_headings(_guide(toc, blocks), standard=False)
    assert [(h.level, h.number, h.title) for h in headings] == [
        (1, "3", "Design Creation with RTL"),           # a labelled root is a chapter, not the document: no unwrapping
        (2, "3.1", "Clocking Guidelines"),              # extends the chapter's number: a section number
        (3, None, "7 Series Device Clocking"),          # does not extend 3.1: the 7 is part of the title
    ]
    assert stats["numbers_kept_as_title"] == 1 and stats["outline_root_unwrapped"] == 0


def test_title_may_start_with_a_quote():
    c = classify("G.2.6 'U's related to conditional expressions", True)
    assert c.number == "G.2.6" and c.title == "'U's related to conditional expressions" and c.level == 3
