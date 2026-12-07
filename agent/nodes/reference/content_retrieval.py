# agent/nodes/reference/content_retrieval.py — read the chosen sections (Python, no model)

from agent.helpers import read_section

MAX_SECTION_CHARS = 12000   # longer sections are cut


def run(state, llm, retriever):
    read = (read_section(retriever, node_id, MAX_SECTION_CHARS) for node_id in state["sections"])
    return {"evidence": list(state.get("evidence", [])) + [section for section in read if section]}
