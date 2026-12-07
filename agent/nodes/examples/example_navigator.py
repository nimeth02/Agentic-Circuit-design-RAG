# agent/nodes/examples/example_navigator.py — choose the groups of examples to look in (rule, else LLM)
#
# The first step of the examples lane, which runs beside the reference lane when the query
# analyzer chose the examples collection. The third argument of the lane's steps is the
# example library (retrieval.ExampleLibrary), not the tree retriever.
#
# It first puts the request in short (brief), for itself and for the selection after it.
# Under the whole state a coding agent sends, the model passed over the right example.
#
# The library's catalog sorts the examples into groups. A collection small enough to be
# read as one list needs no choice: every group is looked in, without a model call.

import json

from agent.helpers import ask_json

MAX_GROUPS = 2
ONE_LIST = 20                # up to this many examples, the selection is shown all of them
MAX_NAMES_CHARS = 400        # per group: the entities in it, as a sample of what it holds
MAX_BRIEF_CHARS = 4000


def brief(question: str) -> str:
    """The request in short: what is asked, and what the block is. A coding agent sends its
    whole state under the question, as one JSON object of tens of thousands of characters:
    of that, only the question above it and the description in its spec are kept. Any other
    request is kept as it is, cut at MAX_BRIEF_CHARS."""
    start = question.find("{")
    try:
        state = json.loads(question[start:question.rfind("}") + 1]) if start >= 0 else None
    except json.JSONDecodeError:
        state = None
    spec = state.get("spec", state) if isinstance(state, dict) else None
    described = str(spec.get("description") or "").strip() if isinstance(spec, dict) else ""
    if not described:
        return question[:MAX_BRIEF_CHARS]
    asked = question[:start].strip().split("\n\n")[0]          # the question itself, without the heading of the state
    return f"{asked}\nThe block: {described}"[:MAX_BRIEF_CHARS]


def run(state, llm, library):
    request = brief(state["question"])
    cards = [library.card(example_id) for example_id in library.example_ids()] if library else []
    inside = {}                                # group -> the entities of its examples
    for card in cards:
        inside.setdefault(card["group"], []).append(card["entity"] or card["id"])
    if len(cards) <= ONE_LIST or len(inside) == 1:
        return {"example_request": request, "example_groups": sorted(inside)}

    holds = library.groups()
    lines = []
    for group in sorted(inside):
        names = ", ".join(inside[group])
        cut = names[:MAX_NAMES_CHARS]
        lines.append(f"{group} | {holds.get(group) or 'designs not sorted into a group yet'}\n"
                     f"    in it ({len(inside[group])}): {cut}{'...' if len(cut) < len(names) else ''}")
    data = ask_json(llm, f"""Request about VHDL / FPGA engineering: {request}

Groups of earlier designs of the team (name | what the group holds, then the designs in it):
{chr(10).join(lines)}

Choose up to {MAX_GROUPS} groups that could hold a design doing the same job as the request,
or a closely related one. Choose none if no group is related.

Reply with JSON only: {{"groups": ["<name>"]}}""")
    chosen = list(dict.fromkeys(g for g in data.get("groups") or [] if isinstance(g, str) and g in inside))[:MAX_GROUPS]
    return {"example_request": request, "example_groups": chosen}
