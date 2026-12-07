import threading
from types import SimpleNamespace

from agent import graph
from agent.nodes import query_analyzer
from agent.nodes.reference import content_retrieval, knowledge_categorizer, tree_navigator
from fpga_knowledge.models import DocumentTree, Node, NodeType
from fpga_knowledge.storage import DocumentStore
from retrieval import TreeRetriever


class FakeLLM:
    """Replays fixed replies in order and records the prompts it was sent. No network."""
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return SimpleNamespace(content=self.replies.pop(0))


def _kb(tmp_path, documents=("D",)) -> TreeRetriever:
    storage = DocumentStore(tmp_path)
    for doc in documents:
        storage.write_text(doc, "sections/clause_8_1.md", "---\nnode_id: x\n---\n\n# 8.1 Wait statement\n\nThe wait statement suspends a process.\n")
        storage.write_text(doc, "sections/clause_8_2.md", "# 8.2 Assertion statement\n\nAn assertion checks a condition.\n")
        subs = [Node(node_id=f"{doc}/clause_8_{i}", title=title, section_number=f"8.{i}", node_type=NodeType.SUBCLAUSE, level=2,
                     parent_id=f"{doc}/clause_8", page_start=120, page_end=122, content_ref=f"sections/clause_8_{i}.md")
                for i, title in ((1, "Wait statement"), (2, "Assertion statement"))]
        top = [Node(node_id=f"{doc}/contents", title="Contents", node_type=NodeType.FRONT_MATTER, level=1, page_start=1, page_end=2),
               Node(node_id=f"{doc}/clause_8", title="Sequential statements", section_number="8", node_type=NodeType.CLAUSE,
                    level=1, page_start=119, page_end=132, children=subs)]
        storage.save(doc, DocumentTree(document_id=doc, title="Doc", edition="2000", document_type="language_standard",
                                       page_count=200, children=top))
    return TreeRetriever(tmp_path)


def test_happy_path_runs_every_node_once_and_returns_the_text_read(tmp_path):
    llm = FakeLLM('<think>hm</think>{"kind": "instruction", "topics": ["wait statement"]}',   # query_analyzer
                  '{"branches": ["D/clause_8", "D/made_up"]}',                    # tree_navigator
                  '```json\n{"sections": ["D/clause_8_1"]}\n```',                 # section_selection
                  '{"sufficient": true, "missing": ""}')                          # evidence_evaluation
    result = graph.ask("What does wait do?", _kb(tmp_path), llm=llm, model="fake")

    assert [s["node"] for s in result["steps"]] == ["query_analyzer", "knowledge_categorizer", "tree_navigator",
                                                    "section_selection", "content_retrieval", "evidence_evaluation"]
    assert len(llm.prompts) == 4                                 # one document: the categorizer made no model call
    navigator, selection, evaluation = llm.prompts[1:]
    assert "D/clause_8 | 8 | Sequential statements" in navigator and "Contents" not in navigator and "D/clause_8_1" not in navigator
    assert "D/clause_8_1 | 8.1 | Wait statement" in selection and "D/clause_8_2 | 8.2" in selection
    assert "The wait statement suspends a process." in evaluation and "node_id: x" not in evaluation    # body only, no front matter
    assert result["sufficient"] is True and result["missing"] == "" and result["model"] == "fake" and "answer" not in result
    assert result["sections_read"] == [{"node_id": "D/clause_8_1", "number": "8.1", "title": "Wait statement", "pages": [120, 122],
                                        "text": "# 8.1 Wait statement\n\nThe wait statement suspends a process.\n"}]   # the original text
    steps = {s["node"]: s["output"] for s in result["steps"]}
    assert steps["tree_navigator"] == {"branches": ["D/clause_8"]}              # the made-up id was dropped
    assert steps["content_retrieval"]["evidence"][0]["chars"] > 0 and "text" not in steps["content_retrieval"]["evidence"][0]


def test_insufficient_evidence_retries_once_then_stops(tmp_path):
    llm = FakeLLM('{"topics": ["assertion"]}',
                  '{"branches": ["D/clause_8"]}', '{"sections": ["D/clause_8_1"]}', '{"sufficient": false, "missing": "the assertion rule"}',
                  '{"branches": ["D/clause_8"]}', '{"sections": ["D/clause_8_2"]}', '{"sufficient": false, "missing": "still"}')
    result = graph.ask("What does assert do?", _kb(tmp_path), llm=llm)

    nodes = [s["node"] for s in result["steps"]]
    assert nodes.count("retry_search") == 1 and nodes.count("tree_navigator") == 2 and nodes[-1] == "evidence_evaluation"
    assert result["sufficient"] is False and result["missing"] == "still" and llm.replies == []
    second_navigator, second_selection = llm.prompts[4], llm.prompts[5]
    assert "Already read: D/clause_8_1" in second_navigator and "Still missing: the assertion rule" in second_navigator
    assert "D/clause_8_2 | 8.2" in second_selection and "D/clause_8_1 | 8.1" not in second_selection   # not offered twice
    assert [s["node_id"] for s in result["sections_read"]] == ["D/clause_8_1", "D/clause_8_2"]


def test_nothing_found_returns_no_sections_and_says_so(tmp_path):
    llm = FakeLLM("no json here", "I cannot decide.", "I cannot decide.")      # analyzer, navigator, navigator again
    result = graph.ask("What is the weather?", _kb(tmp_path), llm=llm)
    assert result["sections_read"] == [] and result["sufficient"] is False and llm.replies == []
    assert result["missing"] == "No section has been read yet."
    assert result["steps"][0]["output"] == {"topics": [], "kind": "unknown", "kind_from": "fallback",
                                            "collections": ["reference", "examples", "errors"], "target": "other"}


def test_analyzer_chooses_the_collections_by_the_kind_of_request():
    def analyse(question, reply):
        return query_analyzer.run({"question": question}, FakeLLM(reply), None)

    explain = analyse("What does a wait statement do?", '{"kind": "instruction", "topics": ["wait statement"]}')
    assert (explain["kind"], explain["kind_from"], explain["collections"]) == ("instruction", "model", ["reference"])
    build = analyse("Write a 16-QAM soft demapper.", '{"kind": "Task", "topics": ["process statement"]}')
    assert (build["kind"], build["collections"]) == ("task", ["reference", "examples"])          # a task needs no known errors
    asked = analyse("My simulation stops at 0 ns, why?", '{"kind": "error", "topics": []}')
    assert (asked["kind_from"], asked["collections"]) == ("model", ["errors", "reference"])
    unsure = analyse("q", '{"kind": "poem", "topics": ["wait"]}')
    assert (unsure["kind"], unsure["kind_from"], unsure["collections"]) == ("unknown", "fallback", ["reference", "examples", "errors"])
    assert unsure["topics"] == ["wait"]                                                          # the topics are still used


def test_analyzer_says_what_the_request_is_for_in_the_same_call():
    def target(reply):
        llm = FakeLLM(reply)
        out = query_analyzer.run({"question": "q"}, llm, None)
        assert len(llm.prompts) == 1 and '"target": "<target>"' in llm.prompts[0]
        return out["target"]

    assert target('{"kind": "task", "topics": [], "target": "rtl"}') == "rtl"
    assert target('{"kind": "task", "topics": [], "target": " Testbench "}') == "testbench"
    assert target('{"kind": "task", "topics": [], "target": "test_vectors"}') == "test_vectors"
    assert target('{"kind": "instruction", "topics": [], "target": "other"}') == "other"
    assert target('{"kind": "task", "topics": [], "target": "poem"}') == "other"           # not one of the four
    assert target('{"kind": "task", "topics": []}') == "other"                             # not said


def test_a_test_vector_request_skips_the_reference_documents_and_is_not_retried():
    def collections(kind):
        reply = f'{{"kind": "{kind}", "topics": [], "target": "test_vectors"}}'
        return query_analyzer.run({"question": "q"}, FakeLLM(reply), None)["collections"]

    assert collections("task") == ["examples"]
    assert collections("error") == ["errors"]
    assert collections("poem") == ["examples", "errors"]                      # no usable kind: the rest of them
    assert collections("instruction") == ["reference"]                        # nothing else to search: kept
    assert graph._after_evaluation({"sufficient": False, "collections": ["examples"]}) == graph.END
    assert graph._after_evaluation({"sufficient": False, "collections": ["reference", "examples"]}) == "retry_search"


def test_a_pasted_tool_message_makes_it_an_error_whatever_the_model_says():
    for message in ("ERROR: [Synth 8-327] inferring latch for variable 'q'", "[DRC NSTD-1] Unspecified I/O Standard",
                    "CRITICAL WARNING: [Timing 38-282] The design failed to meet the timing requirements",
                    "** Error: (vsim-3601) Iteration limit reached at time 0 ns"):
        out = query_analyzer.run({"question": message}, FakeLLM('{"kind": "task", "topics": []}'), None)
        assert (out["kind"], out["kind_from"], out["collections"]) == ("error", "rule", ["errors", "reference"]), message
    for question in ("How do I report an error with an assertion?", "What is the range of data[7-0]?"):
        out = query_analyzer.run({"question": question}, FakeLLM('{"kind": "instruction", "topics": []}'), None)
        assert out["kind_from"] == "model", question                                             # talking about errors is not one


def test_categorizer_asks_the_model_only_when_there_is_a_choice(tmp_path):
    kb = _kb(tmp_path, documents=("A", "B"))
    state = {"question": "q"}
    assert knowledge_categorizer.run(state, FakeLLM('{"documents": ["B", "Z"]}'), kb) == {"documents": ["B"]}
    assert knowledge_categorizer.run(state, FakeLLM("nonsense"), kb) == {"documents": ["A", "B"]}      # search everything


def test_navigator_and_retrieval_limits(tmp_path, monkeypatch):
    kb = _kb(tmp_path)
    monkeypatch.setattr(tree_navigator, "MAX_BRANCHES", 0)
    assert tree_navigator.run({"question": "q", "documents": ["D"]}, FakeLLM('{"branches": ["D/clause_8"]}'), kb) == {"branches": []}
    monkeypatch.setattr(content_retrieval, "MAX_SECTION_CHARS", 10)
    read = content_retrieval.run({"sections": ["D/clause_8_1", "D/clause_8"]}, None, kb)["evidence"]
    assert len(read) == 1 and len(read[0]["text"]) == 10       # cut; the parent has no text of its own and is skipped


def test_navigator_shows_each_section_its_summary_and_subsection_titles(tmp_path, monkeypatch):
    kb = _kb(tmp_path)
    tree = kb.storage.load_tree("D")
    tree.children[1].summary_ref = "summaries/clause_8.md"
    kb.storage.write_text("D", "summaries/clause_8.md", "---\nmodel: m\n---\n\n8 Sequential statements: executed in order.\nConcepts: wait, assertion\n")
    kb.storage.save("D", tree)
    kb = TreeRetriever(tmp_path)
    monkeypatch.setattr(tree_navigator, "MAX_SUMMARY_CHARS", 30)
    llm = FakeLLM('{"branches": ["D/clause_8"]}')
    tree_navigator.run({"question": "q", "documents": ["D"]}, llm, kb)
    assert "    summary: 8 Sequential statements: execu..." in llm.prompts[0] and "model: m" not in llm.prompts[0]
    assert "    subsections: Wait statement; Assertion statement" in llm.prompts[0]


def test_the_agent_uses_the_provider_set_for_its_role(monkeypatch):
    import service.llm_service as svc
    from agent.helpers import get_agent_llm

    svc.reset()
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_API_BASE", "http://localhost:11434")
    monkeypatch.setenv("LLM_MODEL", "local-model")
    monkeypatch.setenv("LLM_PROVIDER_AGENT", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.setenv("OPENROUTER_MODEL", "vendor/model")
    llm, model = get_agent_llm()
    assert model == "vendor/model" and llm.model_name == "vendor/model" and "openrouter" in str(llm.openai_api_base)

    svc.reset()
    monkeypatch.delenv("LLM_PROVIDER_AGENT")                # without the role's own line, the agent follows LLM_PROVIDER
    assert get_agent_llm()[1] == "local-model"
    svc.reset()


def test_stream_reports_each_step_live_with_its_prompt_reply_and_tokens(tmp_path):
    class CountingLLM(FakeLLM):
        def invoke(self, prompt):
            reply = super().invoke(prompt)
            reply.usage_metadata = {"input_tokens": 100, "output_tokens": 7}
            return reply

    llm = CountingLLM('<think>hm</think>{"kind": "instruction", "topics": ["wait"]}', '{"branches": ["D/clause_8"]}', '{"sections": ["D/clause_8_1"]}',
                      '{"sufficient": true}')
    events = list(graph.stream("What does wait do?", _kb(tmp_path), llm=llm, model="fake"))

    names = [e["event"] for e in events]
    assert names[0] == "run_started" and names[-1] == "run_finished"
    assert names[1:-1] == ["step_started", "step_finished"] * 6             # each node announces itself, then reports
    steps = [e["step"] for e in events if e["event"] == "step_finished"]
    analyzer, categorizer, retrieval = steps[0], steps[1], steps[4]
    assert analyzer["kind"] == "llm" and "What does wait do?" in analyzer["llm_calls"][0]["prompt"]
    assert analyzer["llm_calls"][0]["reply"].startswith("<think>hm</think>")  # the raw reply, thinking included
    assert analyzer["llm_calls"][0]["input_tokens"] == 100
    assert analyzer["output"] == {"topics": ["wait"], "kind": "instruction", "kind_from": "model", "collections": ["reference"],
                                  "target": "other"}
    assert categorizer["kind"] == "python" and categorizer["llm_calls"] == []    # one document: no model call
    assert retrieval["input"]["sections"] == ["D/clause_8_1"] and "text" not in retrieval["output"]["evidence"][0]
    result = events[-1]["result"]
    assert result["llm_calls"] == 4 and result["input_tokens"] == 400 and result["output_tokens"] == 28


def test_a_failure_mid_run_is_reported_as_an_event_and_raised_by_ask(tmp_path):
    import pytest

    events = list(graph.stream("q", _kb(tmp_path), llm=FakeLLM()))           # the model has no reply to give
    assert events[-1]["event"] == "error" and "IndexError" in events[-1]["detail"]
    with pytest.raises(RuntimeError):
        graph.ask("q", _kb(tmp_path), llm=FakeLLM())


class StreamingLLM(FakeLLM):
    """A FakeLLM that also writes a reply piece by piece, which is how a run with a stop flag reads it."""
    def __init__(self, *replies):
        super().__init__(*replies)
        self.options, self.open_streams = [], 0

    def stream(self, prompt, **options):
        from langchain_core.messages import AIMessageChunk

        self.prompts.append(prompt)
        self.options.append(options)
        reply = self.replies.pop(0)
        self.open_streams += 1
        try:
            for start in range(0, len(reply), 8):
                yield AIMessageChunk(content=reply[start:start + 8])
            yield AIMessageChunk(content="", usage_metadata={"input_tokens": 100, "output_tokens": 7, "total_tokens": 107})
        finally:
            self.open_streams -= 1                 # read to the end, or closed by the caller


def test_with_a_stop_flag_replies_are_read_as_a_stream_and_the_run_is_the_same(tmp_path):
    analysis = '<think>hm</think>{"kind": "instruction", "topics": ["wait"]}'
    llm = StreamingLLM(analysis, '{"branches": ["D/clause_8"]}', '{"sections": ["D/clause_8_1"]}', '{"sufficient": true}')
    events = list(graph.stream("What does wait do?", _kb(tmp_path), llm=llm, model="fake", stop=threading.Event()))

    assert events[-1]["event"] == "run_finished" and llm.open_streams == 0
    assert llm.options == [{"stream_usage": True}] * 4                      # every model call was read as a stream
    steps = [e["step"] for e in events if e["event"] == "step_finished"]
    assert steps[0]["llm_calls"][0]["reply"] == analysis                    # the pieces, joined
    assert steps[0]["output"]["topics"] == ["wait"]
    result = events[-1]["result"]
    assert [s["node_id"] for s in result["sections_read"]] == ["D/clause_8_1"] and result["sufficient"] is True
    assert result["llm_calls"] == 4 and result["input_tokens"] == 400 and result["output_tokens"] == 28


def test_a_stop_ends_the_model_call_in_flight_and_no_further_step_begins(tmp_path):
    stop = threading.Event()

    class StoppedWhileNavigating(StreamingLLM):
        def stream(self, prompt, **options):
            for count, piece in enumerate(super().stream(prompt, **options)):
                if len(self.prompts) == 2 and count == 1:                   # the second call is the tree navigator's:
                    stop.set()                                              # Stop is pressed while its reply is being written
                yield piece

    llm = StoppedWhileNavigating('{"kind": "instruction", "topics": ["wait"]}', '{"branches": ["D/clause_8"]}',
                                 '{"sections": ["D/clause_8_1"]}', '{"sufficient": true}')
    events = list(graph.stream("What does wait do?", _kb(tmp_path), llm=llm, stop=stop))

    names = [e["event"] for e in events]
    assert names[-1] == "run_stopped" and "run_finished" not in names and "error" not in names
    assert [e["step"]["node"] for e in events if e["event"] == "step_finished"] == ["query_analyzer", "knowledge_categorizer"]
    assert [e["node"] for e in events if e["event"] == "step_started"][-1] == "tree_navigator"     # begun, never finished
    assert len(llm.prompts) == 2 and len(llm.replies) == 2                  # the selection and the evaluation were never asked
    assert llm.open_streams == 0                                            # the stream of the stopped call was closed


def test_a_run_whose_stop_flag_is_already_set_begins_no_step(tmp_path):
    stop, llm = threading.Event(), StreamingLLM("never asked")
    stop.set()
    events = list(graph.stream("q", _kb(tmp_path), llm=llm, stop=stop))
    assert [e["event"] for e in events] == ["run_started", "run_stopped"] and llm.prompts == []
