# agent/nodes/errors/errors_retrieval.py — find the known errors that match a failure (rule, else LLM)
#
# Runs beside the reference lane when the query analyzer chose the errors collection.
# Its third argument is a tree retriever on that collection: one entry per known error,
# its title carrying the tool message code and the symptom, its text the message, the
# cause and the fix.
#   1. Rule: a message code in the request ("[Synth 8-327]") picks the entries whose
#      title carries that code. No model call.
#   2. Otherwise the model picks from the titles.

import re

from agent.helpers import MESSAGE_CODE, ask_json, read_section

MAX_ERRORS = 3
MAX_ERROR_CHARS = 6000   # per entry; a longer one is cut


def _entries(retriever):
    """Every known error: the sections without subsections (the groups above them are only headings)."""
    def leaves(sections):
        for section in sections:
            children = retriever.get_children(section["node_id"])
            yield from leaves(children) if children else [section]

    return [entry for document_id in retriever.document_ids() for entry in leaves(retriever.get_top_level_sections(document_id))]


def run(state, llm, retriever):
    entries = _entries(retriever) if retriever else []
    if not entries:                            # nothing to look in: no model call
        return {"errors": [], "errors_note": "There are no known errors in the collection."}

    codes = list(dict.fromkeys(re.findall(MESSAGE_CODE, state["question"])))
    found = [e for e in entries if any(code.lower() in e["title"].lower() for code in codes)]
    if found:                                  # the code is printed in the request: no model call
        note = f"Found by message code {', '.join(c for c in codes if any(c.lower() in e['title'].lower() for e in found))}."
    else:
        listing = "\n".join(f"{e['node_id']} | {e['title']}" for e in entries)
        data = ask_json(llm, f"""Request about VHDL / FPGA engineering: {state["question"]}

Known errors (id | message or symptom):
{listing}

Choose up to {MAX_ERRORS} known errors that are the failure this request reports, or its likely cause.
Choose none if none matches.

Reply with JSON only: {{"errors": ["<id>"]}}""")
        chosen = data.get("errors") if isinstance(data.get("errors"), list) else []
        # The model often leaves out the catalog's name, the part before the "/": accept the id with or without it.
        found = [e for e in entries if e["node_id"] in chosen or e["node_id"].split("/", 1)[-1] in chosen]
        note = "Chosen by the model from the list of known errors." if found else f"None of the {len(entries)} known errors matches."
    read = (read_section(retriever, e["node_id"], MAX_ERROR_CHARS) for e in found[:MAX_ERRORS])
    return {"errors": [entry for entry in read if entry], "errors_note": note}
