import json
import time
from types import SimpleNamespace

from agent import graph
from agent.nodes.examples import example_files, example_navigator, example_selection
from agent.tests.test_graph import FakeLLM, _kb
from retrieval import ExampleLibrary, example_library


def _examples(root) -> ExampleLibrary:
    """Example folders as the Hardware Agent leaves a project: spec, sources, and tool output beside them."""
    files = {
        "demapper/spec.json": json.dumps({"entity_name": "llr_demap16", "description": "A 16-QAM soft demapper."}),
        "demapper/src/llr_demap16.vhd": "entity llr_demap16 is end;",
        "demapper/tb/llr_demap16_tb.vhd": "entity llr_demap16_tb is end;",
        "demapper/constraints/llr_demap16.xdc": "create_clock -period 10 [get_ports aclk]",
        "demapper/gen_test_vectors.m": "x = randi([0 15], 64, 1);",
        "demapper/history/tb_llr_demap16_tb_115835.vhd": "an old version",
        "demapper/work_proj/xsim_run.tcl": "run all",
        "demapper/.Xil/junk.tcl": "junk",
        "demapper/impl_out/timing_summary.rpt": "a report",
        "timing recovery/src/timing_recovery.vhd": "entity timing_recovery is end;",
        "logs only/work_proj/xsim.log": "a log",
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return ExampleLibrary(root)


GROUPS = {"filters": ("fir", "FIR and IIR filters."), "interfaces": ("uart", "Serial interfaces."),
          "demodulation": ("demap", "Demappers and slicers.")}


def _many(root) -> ExampleLibrary:
    """Thirty examples, which the catalog sorts into three groups, and one it does not list yet."""
    cards = {}
    for group, (stem, _) in GROUPS.items():
        for i in range(10):
            name = f"{stem}_{i}"
            (root / name / "src").mkdir(parents=True)
            (root / name / "src" / f"{name}.vhd").write_text(f"entity {name} is end;", encoding="utf-8")
            cards[name] = {"entity": name, "description": f"Design {i} of {group}.", "files": [f"src/{name}.vhd"], "group": group}
    (root / "new_block" / "src").mkdir(parents=True)
    (root / "new_block" / "src" / "new_block.vhd").write_text("entity new_block is end;", encoding="utf-8")
    catalog = {"groups": {group: holds for group, (_, holds) in GROUPS.items()}, "examples": cards}
    (root / example_library.CATALOG).write_text(json.dumps(catalog), encoding="utf-8")
    return ExampleLibrary(root)


class ByPromptLLM:
    """Answers by what the prompt asks, because the lanes call the model at the same time.
    Each kind of prompt has its replies in order; prompts are kept per kind. No network."""
    MARKS = {"evaluation": "Judging only from this text", "analyzer": "Say what kind of request",
             "groups": "Groups of earlier designs of the team", "examples": "Earlier designs of the team (id",
             "errors": "Known errors (id", "navigator": "Top-level sections", "selection": "sections to read"}

    def __init__(self, delays=None, **replies):
        task = {"analyzer": ['{"kind": "task", "topics": ["process statement"], "target": "rtl"}'], "examples": ['{"examples": ["demapper"]}'],
                "navigator": ['{"branches": ["D/clause_8"]}'], "selection": ['{"sections": ["D/clause_8_1"]}'],
                "evaluation": ['{"sufficient": true, "missing": ""}']}
        self.replies = {kind: list(texts) for kind, texts in (task | replies).items()}
        self.prompts = {kind: [] for kind in self.replies}
        self.delays = delays or {}

    def invoke(self, prompt):
        kind = next(kind for kind, mark in self.MARKS.items() if mark in prompt)
        self.prompts[kind].append(prompt)
        time.sleep(self.delays.get(kind, 0))
        return SimpleNamespace(content=self.replies[kind].pop(0))


def _ask(tmp_path, question, llm):
    return graph.ask(question, _kb(tmp_path / "kb"), llm=llm, examples=_examples(tmp_path / "examples"))


def _choose(question, llm, library) -> dict:
    """The navigator, then the selection, as the examples lane runs them: the state after both."""
    state = {"question": question}
    state |= example_navigator.run(state, llm, library)
    return state | example_selection.run(state, llm, library)


def _listed(prompt) -> list[str]:
    """The lines of the list a prompt of the lane shows the model."""
    return prompt.split("):\n", 1)[1].split("\n\nChoose")[0].splitlines()


def test_library_reads_the_source_files_design_first_and_never_tool_output(tmp_path):
    library = _examples(tmp_path)
    assert library.example_ids() == ["demapper", "timing recovery"]            # a folder without source files is no example
    assert library.card("demapper") == {
        "id": "demapper", "entity": "llr_demap16", "description": "A 16-QAM soft demapper.",
        "files": ["src/llr_demap16.vhd", "constraints/llr_demap16.xdc", "tb/llr_demap16_tb.vhd", "gen_test_vectors.m"], "group": "unsorted"}
    assert library.card("timing recovery")["description"] == ""                 # no spec.json: the file names describe it
    read = library.read("demapper")
    assert [f["file"] for f in read] == ["spec.json", "src/llr_demap16.vhd", "constraints/llr_demap16.xdc", "tb/llr_demap16_tb.vhd",
                                         "gen_test_vectors.m"]
    assert read[1] == {"example": "demapper", "file": "src/llr_demap16.vhd", "text": "entity llr_demap16 is end;"}
    assert [f["file"] for f in library.read("demapper", "design")] == ["spec.json", "src/llr_demap16.vhd"]   # one part of it
    assert [f["file"] for f in library.read("demapper", "testbench")] == ["spec.json", "tb/llr_demap16_tb.vhd"]
    assert [f["file"] for f in library.read("demapper", "test_vectors")] == ["spec.json", "gen_test_vectors.m"]
    assert [f["file"] for f in library.read("timing recovery", "testbench")] == []   # no testbench and no spec: nothing
    assert ExampleLibrary(tmp_path / "missing").example_ids() == []


def test_library_cuts_an_example_at_the_size_limit(tmp_path, monkeypatch):
    library = _examples(tmp_path)
    limit = len(library.read("demapper")[0]["text"]) + 10
    monkeypatch.setattr(example_library, "MAX_EXAMPLE_CHARS", limit)
    read = library.read("demapper")
    assert [f["file"] for f in read] == ["spec.json", "src/llr_demap16.vhd"] and read[1]["text"] == "entity llr"


def test_library_takes_cards_and_groups_from_the_catalog_and_reads_the_rest_from_the_folders(tmp_path):
    _examples(tmp_path)
    catalog = {"groups": {"demodulation": "Demappers and slicers."},
               "examples": {"demapper": {"entity": "llr_demap16", "description": "As the catalog has it.",
                                         "files": ["src/llr_demap16.vhd"], "group": "demodulation"},
                            "gone": {"entity": "gone", "description": "Its folder was deleted.", "files": [], "group": "demodulation"}}}
    (tmp_path / example_library.CATALOG).write_text(json.dumps(catalog), encoding="utf-8")
    library = ExampleLibrary(tmp_path)
    assert library.example_ids() == ["demapper", "timing recovery"] and library.groups() == {"demodulation": "Demappers and slicers."}
    assert library.card("demapper") == {"id": "demapper", **catalog["examples"]["demapper"]}
    assert library.folder_card("demapper")["description"] == "A 16-QAM soft demapper."      # the folder, whatever the catalog says
    assert library.card("timing recovery")["group"] == "unsorted"                            # not in the catalog yet
    assert [f["file"] for f in library.read("demapper", "design")] == ["spec.json", "src/llr_demap16.vhd"]   # text always comes from the folder

    (tmp_path / example_library.CATALOG).write_text("not json", encoding="utf-8")
    assert ExampleLibrary(tmp_path).card("demapper")["group"] == "unsorted" and ExampleLibrary(tmp_path).groups() == {}


def test_the_request_is_put_in_short_when_a_coding_agent_sends_its_state_under_it():
    state = {"spec": {"entity_name": "equalizer", "description": "A 9-tap complex FIR equalizer."}, "rtl": None,
             "requirement_id": "name_equalizer_T-20.31"}
    question = "Write the RTL of entity 'equalizer' from the spec.\n\nSTATE OF THE RTL AGENT (JSON):\n" + json.dumps(state, indent=2)
    assert example_navigator.brief(question) == "Write the RTL of entity 'equalizer' from the spec.\nThe block: A 9-tap complex FIR equalizer."
    assert example_navigator.brief("Write a UART with {8, N, 1} framing.") == "Write a UART with {8, N, 1} framing."   # no state: as it is
    assert example_navigator.brief('Write it.\n{"rtl": null}') == 'Write it.\n{"rtl": null}'                           # a state that says nothing of the block
    long = "Write a FIR filter. " * 500
    assert example_navigator.brief(long) == long[:example_navigator.MAX_BRIEF_CHARS]


def test_selection_lets_the_model_pick_and_only_the_design_of_what_it_picked_is_loaded(tmp_path):
    library = _examples(tmp_path)
    llm = FakeLLM('{"examples": ["demapper", "made_up", "demapper"]}')
    state = _choose("Write a 64-QAM soft demapper.", llm, library)
    assert state["example_groups"] == ["unsorted"] and len(llm.prompts) == 1     # a small collection is one list: no model call for the groups
    assert _listed(llm.prompts[0]) == ["demapper | llr_demap16 | A 16-QAM soft demapper.", "timing recovery | - | files: src/timing_recovery.vhd"]
    assert state["example_ids"] == ["demapper"] and state["examples_note"] == "Chose demapper."
    files = example_files.run(state | {"target": "rtl"}, FakeLLM(), library)["examples"]
    assert [(f["example"], f["file"]) for f in files] == [("demapper", "spec.json"), ("demapper", "src/llr_demap16.vhd")]   # no testbench, no constraints

    by_entity = _choose("Write a soft demapper.", FakeLLM('{"examples": ["llr_demap16"]}'), library)   # the entity written for the id
    assert by_entity["example_ids"] == ["demapper"]
    none = _choose("Write a UART.", FakeLLM('{"examples": []}'), library)
    assert (none["example_ids"], none["examples_note"]) == ([], "None of the 2 examples looked at fits the request.")
    empty = _choose("q", FakeLLM(), None)                                          # nothing to choose from: no model call
    assert (empty["example_ids"], empty["examples_note"]) == ([], "There are no examples in the collection.")
    assert example_files.run(empty, FakeLLM(), None) == {"examples": []}


def test_the_files_loaded_are_the_part_the_request_is_for(tmp_path):
    library = _examples(tmp_path)
    loaded = {target: [f["file"] for f in example_files.run({"example_ids": ["demapper"], "target": target}, FakeLLM(), library)["examples"]]
              for target in ("rtl", "testbench", "test_vectors", "other")}
    assert loaded == {"rtl": ["spec.json", "src/llr_demap16.vhd"],
                      "testbench": ["spec.json", "tb/llr_demap16_tb.vhd"],
                      "test_vectors": ["spec.json", "gen_test_vectors.m"],
                      "other": ["spec.json", "src/llr_demap16.vhd", "constraints/llr_demap16.xdc", "tb/llr_demap16_tb.vhd", "gen_test_vectors.m"]}
    no_target = example_files.run({"example_ids": ["demapper"]}, FakeLLM(), library)["examples"]
    assert [f["file"] for f in no_target] == loaded["other"]                       # not said: the whole example


def test_a_testbench_request_reads_the_testbench_of_the_example(tmp_path):
    llm = ByPromptLLM(analyzer=['{"kind": "task", "topics": ["wait statement"], "target": "testbench"}'])
    result = _ask(tmp_path, "Write the VHDL-2008 testbench of entity 'llr_demap16' that replays test_vectors_in.csv.", llm)
    ran = {s["node"]: s for s in result["steps"]}
    assert ran["query_analyzer"]["output"]["target"] == "testbench"
    assert ran["example_selection"]["output"]["example_ids"] == ["demapper"]         # the request's own entity, by rule
    assert [f["file"] for f in result["examples_read"]] == ["spec.json", "tb/llr_demap16_tb.vhd"]
    assert "[demapper | tb/llr_demap16_tb.vhd]" in llm.prompts["evaluation"][0] and "src/llr_demap16.vhd" not in llm.prompts["evaluation"][0]


def test_selection_takes_the_example_of_the_entity_the_request_is_for_without_the_model(tmp_path):
    library = _examples(tmp_path)
    state = {"spec": {"entity_name": "LLR_Demap16", "description": "A soft demapper."}, "requirement_id": "task_1_timing_recovery_T-1"}
    request = "Write the RTL of entity 'LLR_Demap16' from the spec.\n\nSTATE (JSON):\n" + json.dumps(state)
    out = _choose(request, FakeLLM(), library)                                      # no reply to give: the model is not asked
    assert out["example_request"] == "Write the RTL of entity 'LLR_Demap16' from the spec.\nThe block: A soft demapper."
    assert out["example_ids"] == ["demapper"] and out["examples_note"] == "Chose demapper: the request is for that very entity."

    # Only the entity the request is for counts: not a longer name, and not a name that is somewhere in the text.
    elsewhere = {"spec": {"entity_name": "name_llr_demap16", "description": "A soft demapper, built like llr_demap16."},
                 "lint": "(timing_recovery 2026-11-03: the loop row waited for its valid bit)"}
    for other in ("Write entity llr_demap16_tb.", "Write the block llr_demap16 again.",
                  "Fix the RTL of entity 'name_llr_demap16'.\n\nSTATE (JSON):\n" + json.dumps(elsewhere)):
        asked = FakeLLM('{"examples": []}')
        assert _choose(other, asked, library)["example_ids"] == [] and len(_listed(asked.prompts[0])) == 2   # the model sees both
        assert "Choose up to 2 designs" in asked.prompts[0] and "lint" not in asked.prompts[0]              # the request in short, not the state


def test_navigator_picks_groups_of_a_large_collection_and_the_selection_lists_only_those(tmp_path):
    library = _many(tmp_path)
    llm = FakeLLM('{"groups": ["filters", "made_up", "filters"]}', '{"examples": ["fir_3"]}')
    state = _choose("Write a low-pass FIR filter.", llm, library)
    assert _listed(llm.prompts[0])[:2] == ["demodulation | Demappers and slicers.",
                                           "    in it (10): demap_0, demap_1, demap_2, demap_3, demap_4, demap_5, demap_6, demap_7, demap_8, demap_9"]
    assert _listed(llm.prompts[0])[-2:] == ["unsorted | designs not sorted into a group yet", "    in it (1): new_block"]
    assert state["example_groups"] == ["filters"] and state["example_ids"] == ["fir_3"]
    assert [line.split(" | ")[0] for line in _listed(llm.prompts[1])] == [f"fir_{i}" for i in range(10)]   # the chosen group, nothing else

    named = _choose("Rewrite entity uart_4 with a FIFO.", FakeLLM('{"groups": ["filters"]}'), library)
    assert named["example_ids"] == ["uart_4"]                                       # the request's own entity: taken from a group not chosen
    unrelated = _choose("Write an SPI flash loader.", FakeLLM('{"groups": []}'), library)   # no group: the selection asks nothing
    assert (unrelated["example_ids"], unrelated["examples_note"]) == ([], "No group of examples is related to the request.")


def test_a_task_reads_examples_beside_the_reference_documents(tmp_path):
    llm = ByPromptLLM()
    result = _ask(tmp_path, "Write a 64-QAM soft demapper.", llm)

    nodes = [s["node"] for s in result["steps"]]
    assert sorted(nodes) == sorted(["query_analyzer", "knowledge_categorizer", "tree_navigator", "section_selection", "content_retrieval",
                                    "example_navigator", "example_selection", "example_files", "evidence_evaluation"])
    assert nodes[0] == "query_analyzer" and nodes[-1] == "evidence_evaluation"       # the evaluation ran once, after both lanes
    ran = {s["node"]: s for s in result["steps"]}
    assert {ran[n]["lane"] for n in ("example_navigator", "example_selection", "example_files")} == {"examples"}
    assert {ran[n]["lane"] for n in ("knowledge_categorizer", "tree_navigator", "section_selection", "content_retrieval")} == {"reference"}
    assert ran["query_analyzer"]["lane"] is None
    assert sorted(s["seq"] for s in result["steps"]) == list(range(1, 10)) and all(s["started_at"] > 0 for s in result["steps"])
    assert (ran["example_navigator"]["kind"], ran["example_selection"]["kind"], ran["example_files"]["kind"]) == ("python", "llm", "python")

    assert [f["file"] for f in result["examples_read"]] == ["spec.json", "src/llr_demap16.vhd"]
    assert [s["node_id"] for s in result["sections_read"]] == ["D/clause_8_1"]
    evaluation = llm.prompts["evaluation"][0]
    assert "[demapper | src/llr_demap16.vhd]\nentity llr_demap16 is end;" in evaluation and "llr_demap16_tb" not in evaluation
    assert "The wait statement suspends a process." in evaluation and not any(llm.replies.values())
    assert ran["example_files"]["output"]["examples"][1] == {"example": "demapper", "file": "src/llr_demap16.vhd",
                                                              "chars": 26}        # the trace lists sizes, not text


def test_the_reference_lane_does_not_wait_for_a_slow_examples_lane(tmp_path):
    result = _ask(tmp_path, "Write a 64-QAM soft demapper.", ByPromptLLM(delays={"examples": 0.5}))
    ran = {s["node"]: s for s in result["steps"]}
    examples_ended = ran["example_files"]["started_at"] + ran["example_files"]["took_ms"]
    assert ran["content_retrieval"]["started_at"] < examples_ended                 # the whole lane was through by then
    assert ran["evidence_evaluation"]["started_at"] >= examples_ended - 5         # and the evaluation waited for both


def test_an_instruction_does_not_look_at_the_examples(tmp_path):
    llm = FakeLLM('{"kind": "instruction", "topics": ["wait"]}', '{"branches": ["D/clause_8"]}', '{"sections": ["D/clause_8_1"]}',
                  '{"sufficient": true}')
    result = _ask(tmp_path, "What does wait do?", llm)
    assert not any(s["lane"] == "examples" for s in result["steps"]) and result["examples_read"] == []


def test_a_retry_repeats_only_the_reference_lane_and_keeps_the_examples(tmp_path):
    llm = ByPromptLLM(navigator=['{"branches": ["D/clause_8"]}'] * 2,
                      selection=['{"sections": ["D/clause_8_1"]}', '{"sections": ["D/clause_8_2"]}'],
                      evaluation=['{"sufficient": false, "missing": "assertions"}', '{"sufficient": true}'])
    result = _ask(tmp_path, "Write a demapper with assertions.", llm)

    nodes = [s["node"] for s in result["steps"]]
    assert nodes.count("example_selection") == 1 and nodes.count("knowledge_categorizer") == 1   # the retry starts at the navigator
    assert nodes.count("tree_navigator") == 2 and nodes.count("evidence_evaluation") == 2
    assert [s["node_id"] for s in result["sections_read"]] == ["D/clause_8_1", "D/clause_8_2"]
    assert result["sufficient"] is True and len(result["examples_read"]) == 2 and not any(llm.replies.values())
    assert "Still missing: assertions" in llm.prompts["navigator"][1]
    assert "[demapper | src/llr_demap16.vhd]" in llm.prompts["evaluation"][1]       # still there in the second evaluation
