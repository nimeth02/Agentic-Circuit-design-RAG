# agent/nodes/examples/example_selection.py — choose the examples to read (rule, else LLM)
#
# An example of the entity the request is for ("... of entity 'timing_recovery' ...") is the
# team's earlier version of that very block. It is taken by rule, without the model and
# whatever group it is in, and nothing else is read: asked for one more, the model added a
# loosely related design in some runs and not in others. When the collection has no example
# of that entity, the model chooses among the examples of the groups the navigator chose.
#
# The rule wants that entity exactly. An entity name found anywhere in the request is not
# enough: "a FIR equalizer" in a description took the example of entity equalizer, and
# "timing_recovery" in a lint message took a design the request had nothing to do with.
#
# Both read the request in short, as the navigator put it (example_request).

import re

from agent.helpers import ask_json

MAX_EXAMPLES = 2


def run(state, llm, library):
    cards = [library.card(example_id) for example_id in library.example_ids()] if library else []
    if not cards:                              # nothing to choose from: no model call
        return {"example_ids": [], "examples_note": "There are no examples in the collection."}

    request = state["example_request"]
    asked = re.search(r"\bentity\s+['\"`]?(\w+)", request, re.I)       # the entity the request is for, in any case
    named = [c["id"] for c in cards if asked and c["entity"].lower() == asked.group(1).lower()][:MAX_EXAMPLES]
    if named:
        return {"example_ids": named, "examples_note": f"Chose {', '.join(named)}: the request is for that very entity."}

    listed = [c for c in cards if c["group"] in state["example_groups"]]
    if not listed:
        return {"example_ids": [], "examples_note": "No group of examples is related to the request."}
    listing = "\n".join(f"{c['id']} | {c['entity'] or '-'} | {c['description'] or 'files: ' + ', '.join(c['files'])}" for c in listed)
    data = ask_json(llm, f"""Request about VHDL / FPGA engineering: {request}

Earlier designs of the team (id | entity | what it does):
{listing}

Choose up to {MAX_EXAMPLES} designs whose code would help with this request: one that does the same job,
or a closely related one. Choose none if none is related.

Reply with JSON only: {{"examples": ["<id>"]}}""")
    ids = {c["entity"]: c["id"] for c in listed if c["entity"]} | {c["id"]: c["id"] for c in listed}   # the model may write the entity for the id
    picked = list(dict.fromkeys(ids[e] for e in data.get("examples") or [] if isinstance(e, str) and e in ids))[:MAX_EXAMPLES]
    note = f"Chose {', '.join(picked)}." if picked else f"None of the {len(listed)} examples looked at fits the request."
    return {"example_ids": picked, "examples_note": note}
