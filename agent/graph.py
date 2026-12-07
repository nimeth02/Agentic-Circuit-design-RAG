# agent/graph.py — the agentic RAG graph (vectorless)
#
#                             reference lane
#   START -> query_analyzer -+-> [ knowledge_categorizer -> tree_navigator -> section_selection -> content_retrieval ] -+
#                            |                                 ^                                                        +-> evidence_evaluation -+-> END
#                            +-> [ example_navigator -> example_selection -> example_files ]   examples lane -----------+                        |
#                            +-> errors_retrieval -------------|--------------------------------------------------------+                        |
#                                                              +--------------------------- retry_search <---------------------------------------+
#
# After the query analyzer the lanes run side by side, one per collection it chose:
# the reference lane except for test vectors (MATLAB), the examples lane for a task,
# the errors lane for an error. The reference lane and the examples lane are each a graph of their own inside
# one node of the main graph: LangGraph moves the nodes of one graph forward round by
# round, so as plain nodes a lane's second step would wait for the other lanes' step to
# end. As its own graph a lane goes through all its steps at its own pace while the
# other lanes work. The evidence evaluation runs once every lane is done. A retry
# (evidence not sufficient) repeats only the reference lane, from the tree navigator;
# the examples and errors already read are kept. Without the reference lane there is no retry.
#
# The graph retrieves; it does not write an answer. Its result is the original
# text of the sections, example files and known errors it read, for the caller (a
# coding agent) to use as is.
#
# Each node lives in its own file under agent/nodes, the steps of a lane in that lane's
# folder (reference/, examples/, errors/); agent/tracing.py records what each one did.
# This file only wires them together and runs the graph.
#
#   stream(question)  yields events as the run progresses (what the UI shows live)
#   ask(question)     runs to the end and returns the result
#
# Try it:  python -m agent.graph "Can a process with a sensitivity list contain a wait statement?"

from __future__ import annotations

import itertools
import threading
import time
from typing import Iterator

from langgraph.graph import END, START, StateGraph

from agent.helpers import get_agent_llm
from agent.nodes import evidence_evaluation, query_analyzer, retry_search
from agent.nodes.errors import errors_retrieval
from agent.nodes.examples import example_files, example_navigator, example_selection
from agent.nodes.reference import content_retrieval, knowledge_categorizer, section_selection, tree_navigator
from agent.state import ExamplesFound, RagState
from agent.observability.tracing import RunStopped, traced
from fpga_knowledge.config import get_settings
from retrieval import ExampleLibrary, TreeRetriever

MAX_RETRIES = 1

# The steps of the reference lane, in order.
REFERENCE_STEPS = {
    "knowledge_categorizer": knowledge_categorizer,
    "tree_navigator": tree_navigator,
    "section_selection": section_selection,
    "content_retrieval": content_retrieval,
}

# The steps of the examples lane, in order.
EXAMPLE_STEPS = {
    "example_navigator": example_navigator,
    "example_selection": example_selection,
    "example_files": example_files,
}

# The node of the main graph that is each collection's lane.
LANES = {"reference": "reference_lane", "examples": "examples_lane", "errors": "errors_retrieval"}


def _lanes(state):
    return [node for collection, node in LANES.items() if collection in state["collections"]]


def _reference_entry(state):
    return "tree_navigator" if state.get("attempts") else "knowledge_categorizer"    # a retry keeps the documents chosen


def _after_evaluation(state):
    if state["sufficient"] or state.get("attempts", 0) >= MAX_RETRIES:
        return END
    if "reference" not in state["collections"]:    # a retry repeats only the reference lane, which this request skips
        return END
    return "retry_search"


def _reference_lane(llm, retriever, order, stop=None):
    """The reference steps as a graph of their own (see the top of this file)."""
    lane = StateGraph(RagState)
    for name, node in REFERENCE_STEPS.items():
        lane.add_node(name, traced(name, node, llm, retriever, order, lane="reference", stop=stop))
    lane.add_conditional_edges(START, _reference_entry, ["knowledge_categorizer", "tree_navigator"])
    lane.add_edge("knowledge_categorizer", "tree_navigator")
    lane.add_edge("tree_navigator", "section_selection")
    lane.add_edge("section_selection", "content_retrieval")
    return lane.compile()


def _examples_lane(llm, examples, order, stop=None):
    """The examples steps as a graph of their own, for the same reason as the reference lane.
    It hands back only what it found (ExamplesFound). The reference lane hands back the
    whole state, and two lanes handing back the same key in one round is an error."""
    lane = StateGraph(RagState, output_schema=ExamplesFound)
    for name, node in EXAMPLE_STEPS.items():
        lane.add_node(name, traced(name, node, llm, examples, order, lane="examples", stop=stop))
    lane.add_edge(START, "example_navigator")
    lane.add_edge("example_navigator", "example_selection")
    lane.add_edge("example_selection", "example_files")
    return lane.compile()


def build_graph(llm, retriever, examples=None, errors=None, stop=None):
    """`retriever` reads the reference documents, `examples` (an ExampleLibrary) the code
    examples, `errors` (a TreeRetriever on the errors collection) the known errors.
    None for either: that collection has nothing in it. `stop` is the run's stop flag
    (see stream); every step is given it."""
    order = itertools.count(1)                 # numbers the steps of one run in the order they begin
    graph = StateGraph(RagState)
    graph.add_node("query_analyzer", traced("query_analyzer", query_analyzer, llm, retriever, order, stop=stop))
    graph.add_node("reference_lane", _reference_lane(llm, retriever, order, stop))
    graph.add_node("examples_lane", _examples_lane(llm, examples, order, stop))
    graph.add_node("errors_retrieval", traced("errors_retrieval", errors_retrieval, llm, errors, order, lane="errors", stop=stop))
    graph.add_node("evidence_evaluation", traced("evidence_evaluation", evidence_evaluation, llm, retriever, order, stop=stop))
    graph.add_node("retry_search", traced("retry_search", retry_search, llm, retriever, order, stop=stop))
    graph.add_edge(START, "query_analyzer")
    graph.add_conditional_edges("query_analyzer", _lanes, list(LANES.values()))
    graph.add_edge("reference_lane", "evidence_evaluation")       # each lane is one node of this graph, so they all end
    graph.add_edge("examples_lane", "evidence_evaluation")        # in the same round and the evaluation runs once, after
    graph.add_edge("errors_retrieval", "evidence_evaluation")     # them
    graph.add_conditional_edges("evidence_evaluation", _after_evaluation, [END, "retry_search"])
    graph.add_edge("retry_search", "reference_lane")
    return graph.compile()


def stream(question: str, retriever: TreeRetriever | None = None, llm=None, model: str = "",
           examples: ExampleLibrary | None = None, errors: TreeRetriever | None = None,
           stop: threading.Event | None = None) -> Iterator[dict]:
    """Run the graph for one question, yielding an event at each point of progress:
        {"event": "run_started", "question", "model", "started_at"}
        {"event": "step_started", "node", "started_at", "seq", "lane"}
        {"event": "step_finished", "step"}        step: node, started_at, seq, lane, kind, input, llm_calls, output, took_ms
        {"event": "run_finished", "result"}       result: sections_read, examples_read, errors_read, sufficient, missing, steps, tokens, took_ms
        {"event": "error", "detail"}              instead of run_finished when something fails
        {"event": "run_stopped", "took_ms"}       instead of run_finished when `stop` was set
    `stop` lets the caller end the run early: set it (from any thread) and no further
    step begins, the model call in flight is ended, and the stream closes with run_stopped.
    sections_read holds each section's original text (node_id, number, title, pages, text),
    examples_read each example file's (example, file, text), errors_read each known
    error's (same keys as a section); sufficient / missing say whether that text covers
    the question and what it lacks. started_at is clock time in ms, seq the order the
    steps began in, lane "reference", "examples", "errors" or None; steps of different
    lanes that overlap in time ran side by side.
    Without `retriever` the configured knowledge base is used, examples and errors
    included. With one, only the collections passed in are searched.
    """
    started = time.perf_counter()
    try:
        if llm is None:
            llm, model = get_agent_llm()
        yield {"event": "run_started", "question": question, "model": model, "started_at": round(time.time() * 1000)}

        if retriever is None:
            retriever, examples = TreeRetriever(), examples or ExampleLibrary()
            errors = errors or TreeRetriever(get_settings().kb_errors_dir)
        steps, state = [], {}
        for inside, mode, chunk in build_graph(llm, retriever, examples, errors, stop).stream(
                {"question": question.strip()}, stream_mode=["custom", "values"], subgraphs=True):
            if mode == "values":
                if not inside:                     # the main graph's state, not a lane's own
                    state = chunk                  # the latest full state; the last one is the final state
            else:
                if chunk["event"] == "step_finished":
                    steps.append(chunk["step"])
                yield chunk

        calls = [call for step in steps for call in step["llm_calls"]]
        yield {"event": "run_finished", "result": {
            "question": question, "sections_read": state.get("evidence", []),
            "examples_read": state.get("examples", []), "errors_read": state.get("errors", []),
            "sufficient": state["sufficient"], "missing": state["missing"],
            "steps": steps, "model": model, "llm_calls": len(calls),
            "input_tokens": sum(c["input_tokens"] or 0 for c in calls),
            "output_tokens": sum(c["output_tokens"] or 0 for c in calls),
            "took_ms": round((time.perf_counter() - started) * 1000),
        }}
    except RunStopped:
        yield {"event": "run_stopped", "took_ms": round((time.perf_counter() - started) * 1000)}
    except Exception as error:                     # the caller is mid-stream: report it as an event
        yield {"event": "error", "detail": f"{type(error).__name__}: {error}"}


def ask(question: str, retriever: TreeRetriever | None = None, llm=None, model: str = "",
        examples: ExampleLibrary | None = None, errors: TreeRetriever | None = None) -> dict:
    """Run the graph to the end and return the result (see stream)."""
    for event in stream(question, retriever, llm, model, examples, errors):
        if event["event"] == "error":
            raise RuntimeError(event["detail"])
        if event["event"] == "run_finished":
            return event["result"]
    raise RuntimeError("the graph ended without a result")


if __name__ == "__main__":
    import sys

    for event in stream(" ".join(sys.argv[1:]) or "What is a wait statement?"):
        if event["event"] == "step_finished":
            step = event["step"]
            tokens = sum((c["input_tokens"] or 0) + (c["output_tokens"] or 0) for c in step["llm_calls"])
            print(f"{step['node']:<22} {step['kind']:<6} {step['took_ms'] / 1000:>6.1f}s {tokens:>6} tok  {step['output']}")
        elif event["event"] == "run_finished":
            result = event["result"]
            for s in result["sections_read"]:
                print(f"\n=== {s['node_id']} | {s['number'] or '-'} | {s['title']} | p.{s['pages'][0]}-{s['pages'][1]} ===\n{s['text']}")
            for f in result["examples_read"]:
                print(f"\n=== example {f['example']} | {f['file']} ===\n{f['text']}")
            for e in result["errors_read"]:
                print(f"\n=== known error {e['node_id']} | {e['title']} ===\n{e['text']}")
            print(f"\nsufficient: {result['sufficient']}" + (f" (missing: {result['missing']})" if result["missing"] else ""))
            print(f"[{result['model']}, {result['took_ms'] / 1000:.1f}s, "
                  f"{result['input_tokens']} in / {result['output_tokens']} out tokens]")
        elif event["event"] == "error":
            print("ERROR:", event["detail"])
