from agent import graph
from agent.nodes import query_analyzer
from agent.nodes.errors import errors_retrieval
from agent.tests.test_examples_retrieval import ByPromptLLM, _examples
from agent.tests.test_graph import FakeLLM, _kb
from fpga_knowledge.models import DocumentTree, Node, NodeType
from fpga_knowledge.storage import DocumentStore
from retrieval import TreeRetriever


def _errors(root) -> TreeRetriever:
    """A small catalog of known errors in the tree format: one group with three errors."""
    storage = DocumentStore(root)
    entries = {
        "latch": ("5.1", "[Synth 8-327] inferring latch for variable (signal not assigned on every path)", "Fix: give the signal a default value."),
        "iteration": ("5.2", "FATAL_ERROR: Iteration limit 10000 is reached (zero-delay loop)", "Fix: break the combinational loop."),
        "drivers": ("5.3", "[Synth 8-6859] multi-driven net / [DRC MDRV-1] Multiple Driver Nets", "Fix: drive the signal from one process."),
    }
    children = []
    for local, (number, title, text) in entries.items():
        storage.write_text("KNOWN_ERRORS", f"sections/{local}.md", f"---\nnode_id: x\n---\n\n# {number} {title}\n\n{text}\n")
        children.append(Node(node_id=f"KNOWN_ERRORS/{local}", title=title, section_number=number, node_type=NodeType.SECTION, level=2,
                             parent_id="KNOWN_ERRORS/synthesis", page_start=1, page_end=1, content_ref=f"sections/{local}.md"))
    group = Node(node_id="KNOWN_ERRORS/synthesis", title="Vivado synthesis messages", section_number="5", node_type=NodeType.CHAPTER,
                 level=1, page_start=1, page_end=1, children=children)
    storage.save("KNOWN_ERRORS", DocumentTree(document_id="KNOWN_ERRORS", title="Known errors", document_type="error_catalog",
                                              page_count=1, children=[group]))
    return TreeRetriever(root)


def _ask(tmp_path, question, llm):
    return graph.ask(question, _kb(tmp_path / "kb"), llm=llm, examples=_examples(tmp_path / "examples"), errors=_errors(tmp_path / "errors"))


def test_node_finds_an_error_by_its_message_code_without_the_model(tmp_path):
    catalog = _errors(tmp_path)
    out = errors_retrieval.run({"question": "WARNING: [Synth 8-327] inferring latch for variable 'q_reg'"}, FakeLLM(), catalog)
    assert [e["node_id"] for e in out["errors"]] == ["KNOWN_ERRORS/latch"] and out["errors_note"] == "Found by message code [Synth 8-327]."
    assert out["errors"][0]["number"] == "5.1" and "give the signal a default value" in out["errors"][0]["text"]
    second = errors_retrieval.run({"question": "[drc mdrv-1] what now?"}, FakeLLM(), catalog)       # the second code of a title, in any case
    assert [e["node_id"] for e in second["errors"]] == ["KNOWN_ERRORS/drivers"]


def test_node_lets_the_model_pick_when_no_recorded_code_is_in_the_request(tmp_path):
    catalog = _errors(tmp_path)
    llm = FakeLLM('{"errors": ["KNOWN_ERRORS/iteration", "made_up"]}')
    out = errors_retrieval.run({"question": "My simulation stops at 0 ns."}, llm, catalog)
    assert "KNOWN_ERRORS/iteration | FATAL_ERROR: Iteration limit 10000 is reached (zero-delay loop)" in llm.prompts[0]
    assert "Vivado synthesis messages" not in llm.prompts[0]                       # the group is a heading, not an error
    assert [e["node_id"] for e in out["errors"]] == ["KNOWN_ERRORS/iteration"]
    assert out["errors_note"] == "Chosen by the model from the list of known errors."
    short = errors_retrieval.run({"question": "My simulation stops at 0 ns."}, FakeLLM('{"errors": ["iteration"]}'), catalog)
    assert [e["node_id"] for e in short["errors"]] == ["KNOWN_ERRORS/iteration"]    # the id without the catalog's name, as the model writes it
    assert errors_retrieval.run({"question": "q?"}, FakeLLM('{"errors": "iteration"}'), catalog)["errors"] == []   # not a list: nothing chosen

    unrecorded = errors_retrieval.run({"question": "ERROR: [Place 30-58] IO placement is infeasible"}, FakeLLM('{"errors": []}'), catalog)
    assert unrecorded == {"errors": [], "errors_note": "None of the 3 known errors matches."}      # a code nobody recorded: the model is asked
    empty = errors_retrieval.run({"question": "q"}, FakeLLM(), None)                # nothing to look in: no model call
    assert empty == {"errors": [], "errors_note": "There are no known errors in the collection."}


def test_a_simulator_fatal_error_line_is_an_error_by_rule():
    out = query_analyzer.run({"question": "FATAL_ERROR: Iteration limit 10000 is reached."}, FakeLLM('{"kind": "instruction", "topics": []}'), None)
    assert (out["kind"], out["kind_from"], out["collections"]) == ("error", "rule", ["errors", "reference"])


def test_an_error_looks_up_the_known_errors_beside_the_reference_documents(tmp_path):
    llm = ByPromptLLM(analyzer=['{"kind": "task", "topics": ["if statement"]}'])     # the pasted message decides, not this "task"
    result = _ask(tmp_path, "WARNING: [Synth 8-327] inferring latch for variable 'q_reg'. How do I fix it?", llm)

    nodes = [s["node"] for s in result["steps"]]
    assert "errors_retrieval" in nodes and "example_selection" not in nodes          # an error does not look at examples
    assert nodes.count("evidence_evaluation") == 1 and nodes[-1] == "evidence_evaluation"
    ran = {s["node"]: s for s in result["steps"]}
    assert ran["query_analyzer"]["output"]["kind_from"] == "rule"
    assert ran["errors_retrieval"]["lane"] == "errors" and ran["errors_retrieval"]["kind"] == "python"   # found by its code
    assert [e["node_id"] for e in result["errors_read"]] == ["KNOWN_ERRORS/latch"] and result["examples_read"] == []
    evaluation = llm.prompts["evaluation"][0]
    assert "[KNOWN_ERRORS/latch | 5.1 | [Synth 8-327] inferring latch" in evaluation and "give the signal a default value" in evaluation
    assert "The wait statement suspends a process." in evaluation
    shown = ran["errors_retrieval"]["output"]["errors"][0]
    assert shown["chars"] > 0 and "text" not in shown                                # the trace lists sizes, not text


def test_a_request_of_unknown_kind_searches_all_three_collections_side_by_side(tmp_path):
    llm = ByPromptLLM(analyzer=['{"topics": []}'], errors=['{"errors": ["KNOWN_ERRORS/iteration"]}'])
    result = _ask(tmp_path, "The demapper simulation stops at 0 ns.", llm)

    nodes = [s["node"] for s in result["steps"]]
    assert {"knowledge_categorizer", "example_selection", "errors_retrieval"} <= set(nodes)
    assert nodes.count("evidence_evaluation") == 1 and nodes[-1] == "evidence_evaluation"   # once, after all three lanes
    assert [e["node_id"] for e in result["errors_read"]] == ["KNOWN_ERRORS/iteration"]
    assert len(result["examples_read"]) == 5                                         # no target either: the whole example
    assert [s["node_id"] for s in result["sections_read"]] == ["D/clause_8_1"]
    assert not any(llm.replies.values())
