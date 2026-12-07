# agent/nodes/retry_search.py — start another round of navigation (Python, no model)
#
# The evidence is kept; the navigator is told what was read and what is missing.


def run(state, llm, retriever):
    return {"attempts": state.get("attempts", 0) + 1, "branches": [], "sections": []}
