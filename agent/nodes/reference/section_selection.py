# agent/nodes/reference/section_selection.py — choose the sections to read (LLM)

from agent.helpers import ask_json, line

MAX_SECTIONS = 5


def _subtree(retriever, node_id):
    """A section and every section below it."""
    found = [retriever.get_section(node_id)]
    for child in retriever.get_children(node_id):
        found += _subtree(retriever, child["node_id"])
    return found


def run(state, llm, retriever):
    read = {e["node_id"] for e in state.get("evidence", [])}
    candidates = [s for branch in state["branches"] for s in _subtree(retriever, branch) if s["node_id"] not in read]
    if not candidates:
        return {"sections": []}

    data = ask_json(llm, f"""Question about VHDL / FPGA engineering: {state["question"]}
Topics: {", ".join(state.get("topics", []))}

Sections (id | number | title | pages):
{chr(10).join(line(s) for s in candidates)}

Choose up to {MAX_SECTIONS} sections to read. A section with subsections holds only its
introduction, so prefer the most specific section whose title fits.

Reply with JSON only: {{"sections": ["<id>"]}}""")
    ids = [s["node_id"] for s in candidates]
    return {"sections": [s for s in data.get("sections") or [] if s in ids][:MAX_SECTIONS]}
