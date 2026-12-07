# agent/nodes/query_analyzer.py — the kind of request, the collections it needs, and the topics (rule + LLM)
#
# The knowledge base has three collections:
#   reference   standards and vendor guides
#   examples    the team's earlier code
#   errors      known errors and how they were fixed
# A request searches only the collections its kind needs (COLLECTIONS). The kind comes
# from a rule when the request carries a pasted tool message, otherwise from the model,
# in the same call that lists the topics. Without a usable kind, every collection is searched.
#
# The same call also says what the request is for (TARGETS): the examples lane reads that part
# of an example (agent/nodes/examples/example_files.py). Without a usable answer it is "other".
# A request for test vectors (MATLAB) does not search the reference documents, which are VHDL
# and Vivado guides, unless they are its only collection.

import re

from agent.helpers import MESSAGE_CODE, ask_json


MAX_TOPICS = 12

COLLECTIONS = {
    "instruction": ["reference"],              # explain or look up: the documents are enough
    "task": ["reference", "examples"],         # write or change code: also how it was built before
    "error": ["errors", "reference"],          # something failed: known fixes first, then the rule behind it
}
ALL_COLLECTIONS = ["reference", "examples", "errors"]
TARGETS = ["rtl", "testbench", "test_vectors", "other"]

# A pasted tool message: a Vivado message code ("[Synth 8-327]", "[DRC NSTD-1]"), a log
# line prefix ("ERROR:", "FATAL_ERROR:", "CRITICAL WARNING:") or a simulator's "** Error".
_TOOL_MESSAGE = re.compile(MESSAGE_CODE + r"|\b(?:ERROR|FATAL_ERROR|CRITICAL WARNING):|\*\* ?(?:Error|Fatal)")


def run(state, llm, retriever):
    data = ask_json(llm, f"""Question about VHDL / FPGA engineering: {state["question"]}

1. Say what kind of request it is, one of:
   "instruction"  it asks to explain or look up something: a rule, a definition, how a construct or tool works
   "task"         it asks to write, design or change code or constraints
   "error"        it reports something that failed (a tool message, a failing build or simulation) and wants the cause or the fix

2. List up to {MAX_TOPICS} topics to look up, most important first, named the way a reference manual
names them (for example "wait statement", "signal assignment"). List only VHDL language
constructs needed to answer or implement it, not the application domain, tools or protocols.
A simple question needs only one or two topics.

3. Say what the request is for, one of:
   "rtl"           synthesizable HDL of a design: an entity and its architecture
   "testbench"     a testbench that simulates a design and checks its outputs
   "test_vectors"  the MATLAB code that makes the test vectors (the input and expected output files)
   "other"         anything else: constraints, build scripts, or a question about none of these

Reply with JSON only: {{"kind": "<kind>", "topics": ["<topic>"], "target": "<target>"}}""")
    topics = data.get("topics")
    said = data.get("kind")
    target = data.get("target")
    target = target.strip().lower() if isinstance(target, str) and target.strip().lower() in TARGETS else "other"
    if _TOOL_MESSAGE.search(state["question"]):
        kind, kind_from = "error", "rule"                      # the message is there to see, whatever the model says
    elif isinstance(said, str) and said.strip().lower() in COLLECTIONS:
        kind, kind_from = said.strip().lower(), "model"
    else:
        kind, kind_from = "unknown", "fallback"                # no usable reply: search everything
    collections = COLLECTIONS.get(kind, ALL_COLLECTIONS)
    if target == "test_vectors" and len(collections) > 1:     # MATLAB: the VHDL and Vivado guides have none of it
        collections = [c for c in collections if c != "reference"]
    return {"topics": [str(t) for t in topics][:MAX_TOPICS] if isinstance(topics, list) else [],
            "kind": kind, "kind_from": kind_from, "collections": collections, "target": target}
