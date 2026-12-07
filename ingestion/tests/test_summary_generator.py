from types import SimpleNamespace

import pytest

from fpga_knowledge.models import DocumentTree, Node, NodeType
from ingestion.processors import summary_generator as sg
from fpga_knowledge.storage import DocumentStore


class FakeLLM:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return SimpleNamespace(content=self.reply)


@pytest.fixture
def doc(settings):
    storage = DocumentStore(settings.kb_output_dir)
    long = "The entity header shall declare ports. " * 20
    nodes = [Node(node_id="D/clause_1", title="Entities", section_number="1", node_type=NodeType.CLAUSE, level=1,
                  page_start=1, page_end=1, content_ref="sections/clause_1.md"),
             Node(node_id="D/clause_2", title="Short", section_number="2", node_type=NodeType.CLAUSE, level=1,
                  page_start=2, page_end=2, content_ref="sections/clause_2.md")]
    storage.write_text("D", "sections/clause_1.md", "---\nx: 1\n---\n\n# 1 Entities\n\n" + long)
    storage.write_text("D", "sections/clause_2.md", "---\nx: 1\n---\n\n# 2 Short\n\ntiny")
    storage.save("D", DocumentTree(document_id="D", title="Doc", document_type="language_standard", page_count=2, children=nodes))
    return storage


def test_summaries_are_stored_apart_tagged_and_reused(doc, settings):
    llm = FakeLLM("<think>hmm</think>1 Entities: the header shall declare ports.\nConcepts: entity header, port")
    counts = sg.summarize_document(doc, "D", settings, llm=llm, model="fake")
    assert counts == {"summarised": 1, "skipped_short": 1, "reused": 0, "no_content": 0, "truncated": 0}
    assert "The entity header shall declare ports." in llm.prompts[0] and "Section: 1 Entities" in llm.prompts[0]
    tree = doc.load_tree("D")
    assert tree.children[0].summary_ref == "summaries/clause_1.md" and tree.children[1].summary_ref is None
    text = doc.read_text("D", "summaries/clause_1.md")
    assert 'content_type: "generated_summary"' in text and 'model: "fake"' in text and "<think>" not in text
    assert text.rstrip().endswith("Concepts: entity header, port")
    assert "shall declare ports" in doc.read_text("D", "sections/clause_1.md")   # source untouched

    again = sg.summarize_document(doc, "D", settings, llm=llm, model="fake")
    assert again["reused"] == 1 and len(llm.prompts) == 1                         # no second call


def test_a_standard_is_summarised_around_its_rules_a_guide_around_its_code_snippets(doc, settings):
    llm = FakeLLM("1 Entities: the header shall declare ports.\nConcepts: entity header")
    sg.summarize_document(doc, "D", settings, llm=llm, model="fake")
    assert "normative words" in llm.prompts[0] and "code snippet" not in llm.prompts[0]

    tree = doc.load_tree("D")
    tree.document_type = "user_guide"
    doc.save("D", tree)
    sg.summarize_document(doc, "D", settings, llm=llm, model="other")            # another model: summarised again
    assert "code snippet" in llm.prompts[1] and "normative words" not in llm.prompts[1]


def test_top_level_only_summarises_the_chapters_not_front_matter_or_subsections(settings):
    storage = DocumentStore(settings.kb_output_dir)
    long = "Use the RAM_STYLE attribute to choose a block RAM. " * 20

    def node(local, title, node_type, level, **fields):
        storage.write_text("G", f"sections/{local}.md", f"---\nx: 1\n---\n\n# {title}\n\n" + long)
        return Node(node_id=f"G/{local}", title=title, node_type=node_type, level=level, page_start=1, page_end=1,
                    content_ref=f"sections/{local}.md", **fields)

    section = node("ram_style", "RAM_STYLE", NodeType.SUBSECTION, 2, parent_id="G/chapter_1")
    storage.save("G", DocumentTree(document_id="G", title="Guide", document_type="user_guide", page_count=1, children=[
        node("table_of_contents", "Table of Contents", NodeType.FRONT_MATTER, 1),
        node("chapter_1", "Synthesis Attributes", NodeType.CHAPTER, 1, section_number="1", children=[section])]))
    llm = FakeLLM("1 Synthesis Attributes: RAM_STYLE chooses the RAM.\nConcepts: RAM_STYLE")
    counts = sg.summarize_document(storage, "G", settings, llm=llm, model="fake", top_level_only=True)
    assert counts["summarised"] == 1 and len(llm.prompts) == 1 and "Section: 1 Synthesis Attributes" in llm.prompts[0]
    assert storage.exists("G", "summaries/chapter_1.md")
    assert not storage.exists("G", "summaries/table_of_contents.md") and not storage.exists("G", "summaries/ram_style.md")
    tree = storage.load_tree("G")
    assert tree.children[1].summary_ref == "summaries/chapter_1.md" and tree.children[1].children[0].summary_ref is None


def test_no_content_reply_leaves_no_summary(doc, settings):
    counts = sg.summarize_document(doc, "D", settings, llm=FakeLLM(sg.NO_CONTENT), model="fake")
    assert counts["no_content"] == 1 and not doc.exists("D", "summaries/clause_1.md")


def test_refuses_non_local_provider(doc, settings, monkeypatch):
    import service.llm_service as svc

    monkeypatch.setattr(svc, "get_llm_config", lambda: SimpleNamespace(provider="openrouter", model="x"))
    with pytest.raises(RuntimeError, match="local"):
        sg.summarize_document(doc, "D", settings)
