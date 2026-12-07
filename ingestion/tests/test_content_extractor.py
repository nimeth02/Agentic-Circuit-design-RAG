from fpga_knowledge.models import Block, Heading, NodeType
from fpga_knowledge.storage import body_text
from ingestion.processors.content_extractor import own_end_page, render_section, split_sections
from ingestion.tests.conftest import block


def test_split_sections_respects_heading_spans(standard_blocks):
    headings = [Heading(1, "Design entities", "1", NodeType.CLAUSE, 1, 2),
                Heading(3, "Entity declarations", "1.1", NodeType.SUBCLAUSE, 2, 2),
                Heading(13, "(informative) Syntax summary", "A", NodeType.ANNEX, 1, 5, span=3)]
    preamble, bodies = split_sections(standard_blocks, headings)
    assert [b.text for b in preamble] == ["Copyright notice on the title page."]
    assert [b.text[:12] for b in bodies[0]] == ["A design ent"]
    assert bodies[1][0].kind == "code" and len(bodies[1]) == 9      # up to the annex heading
    assert bodies[2][0].text == "abstract_literal ::= decimal_literal"  # the 3 title blocks are consumed
    assert own_end_page(headings[1], bodies[1]) == 4


def test_render_keeps_wording_structure_and_page_markers():
    body = [
        block("text", "The entity shall have an interface; it may not be shared.", 2),
        block("list_item", "— An entity declaration with ports only:", 2, y=120),
        block("code", "entity E is\n    port (A: in Bit);\nend E;", 2, y=140, preformatted=True),
        block("code", "-- a comment line split off by the layout model", 2, y=160, preformatted=True),
        block("table", "| a | b |\n|---|---|\n| 1 | 2 |", 3),
        block("table", "Kind:    Function.\nPrefix:  Any type T.", 3, y=130, preformatted=True),
        block("footnote", "Footnote text.", 3, y=200),
    ]
    out = render_section({"node_id": "D/clause_1", "section_number": "1"}, "1 Design entities", body)
    md = out.markdown
    assert md.startswith('---\nnode_id: "D/clause_1"\nsection_number: "1"\ncontent_type: "extracted_source"\n---\n\n# 1 Design entities')
    assert "shall have an interface; it may not be shared." in md     # normative words untouched
    assert "<!-- page 2 -->" in md and "<!-- page 3 -->" in md
    assert "- An entity declaration with ports only:" in md
    assert "```\nentity E is\n    port (A: in Bit);\nend E;\n-- a comment line split off by the layout model\n```" in md  # merged listing
    assert "| a | b |" in md and "```\nKind:    Function.\nPrefix:  Any type T.\n```" in md
    assert "[footnote] Footnote text." in md
    assert (out.tables, out.code_blocks, out.pages) == (2, 1, [2, 3])
    assert body_text(md).startswith("# 1 Design entities")


def test_fence_grows_when_code_contains_backticks():
    out = render_section({}, None, [Block("code", "x = `a` ```b```", 1, bbox=(0, 0, 1, 1))])
    assert "````\nx = `a` ```b```\n````" in out.markdown


def test_picture_placeholder_is_explicit():
    out = render_section({}, None, [Block("picture", "", 7, bbox=(0, 0, 1, 1))])
    assert "<!-- figure on page 7: image content not extracted -->" in out.markdown
