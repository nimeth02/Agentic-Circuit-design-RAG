# agent/nodes/evidence_evaluation.py — is what was read enough to answer? (LLM)
#
# Runs once every lane has finished, on everything they read: the sections of the
# reference documents, the files of the examples and the known errors.

from agent.helpers import ask_json


def evidence_text(evidence):
    """The sections read, each under a header the model can cite: [id | number | title | pages]."""
    return "\n\n".join(f"[{e['node_id']} | {e['number'] or '-'} | {e['title']} | p.{e['pages'][0]}-{e['pages'][1]}]\n{e['text']}"
                       for e in evidence)


def examples_text(examples):
    """The example files read, each under a header: [example | file]."""
    return "\n\n".join(f"[{e['example']} | {e['file']}]\n{e['text']}" for e in examples)


def run(state, llm, retriever):
    evidence, examples, errors = (state.get(key) or [] for key in ("evidence", "examples", "errors"))
    if not (evidence or examples or errors):   # nothing was read: no model call
        return {"sufficient": False, "missing": "No section has been read yet."}

    read = []
    if evidence:
        read.append(f"Text read from the reference documents:\n{evidence_text(evidence)}")
    if examples:
        read.append(f"Earlier designs of the team that do a similar job:\n{examples_text(examples)}")
    if errors:
        read.append(f"Known errors that match, with their cause and fix:\n{evidence_text(errors)}")
    data = ask_json(llm, f"""Question about VHDL / FPGA engineering: {state["question"]}

{(chr(10) * 2).join(read)}

Judging only from this text: is it enough to answer the whole question?

Reply with JSON only: {{"sufficient": true or false, "missing": "<what is still needed, or empty>"}}""")
    return {"sufficient": data.get("sufficient") is not False,     # no usable reply: go with what was read
            "missing": str(data.get("missing") or "")}
