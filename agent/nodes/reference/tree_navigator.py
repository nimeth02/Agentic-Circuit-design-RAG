# agent/nodes/reference/tree_navigator.py — choose the top-level sections to open (LLM)

from agent.helpers import ask_json, line

MAX_BRANCHES = 5
MAX_SUMMARY_CHARS = 1000     # per section; the whole list has to fit a local model's context


def _describe(retriever, section):
    """A top-level section's line, plus what is inside it: its generated summary
    (which covers only the section's own introduction, and is often absent) and
    the titles of its direct subsections."""
    lines = [line(section)]
    summary = " ".join((retriever.get_section_summary(section["node_id"]) or "").split())
    if summary:
        cut = summary[:MAX_SUMMARY_CHARS]
        lines.append(f"    summary: {cut}{'...' if len(cut) < len(summary) else ''}")
    titles = [child["title"] for child in retriever.get_children(section["node_id"])]
    if titles:
        lines.append(f"    subsections: {'; '.join(titles)}")
    return "\n".join(lines)


def run(state, llm, retriever):
    top_level = [s for doc_id in state["documents"] for s in retriever.get_top_level_sections(doc_id)
                 if s["node_type"] != "front_matter"]          # title pages and contents never help
    if not top_level:
        return {"branches": []}

    retry = ""
    if state.get("attempts"):                                   # a second round: say what the first one lacked
        read = ", ".join(e["node_id"] for e in state["evidence"]) or "nothing"
        retry = f"\nAlready read: {read}\nStill missing: {state.get('missing')}\n"
    data = ask_json(llm, f"""Question about VHDL / FPGA engineering: {state["question"]}
Topics: {", ".join(state.get("topics", []))}
{retry}
Top-level sections (id | number | title | pages, then a summary and subsection titles where there are any):
{chr(10).join(_describe(retriever, s) for s in top_level)}

Choose up to {MAX_BRANCHES} sections whose subsections should be opened to answer the question.

Reply with JSON only: {{"branches": ["<id>"]}}""")
    ids = [s["node_id"] for s in top_level]
    return {"branches": [b for b in data.get("branches") or [] if b in ids][:MAX_BRANCHES]}
