# agent/nodes/reference/knowledge_categorizer.py — choose the documents to search (rule, else LLM)

from agent.helpers import ask_json


def run(state, llm, retriever):
    ids = retriever.document_ids()
    if len(ids) <= 1:                      # nothing to choose: no model call
        return {"documents": ids}

    catalog = []
    for doc_id in ids:
        tree = retriever.get_document_tree(doc_id)
        catalog.append(f"{doc_id} | {tree['title']} | edition {tree.get('edition') or '-'}")
    data = ask_json(llm, f"""Question about VHDL / FPGA engineering: {state["question"]}

Documents (id | title | edition):
{chr(10).join(catalog)}

Choose the documents that could contain the answer. When several editions of the same
document are listed, choose only the newest unless the question names an edition.

Reply with JSON only: {{"documents": ["<id>"]}}""")
    chosen = [d for d in data.get("documents") or [] if d in ids]
    return {"documents": chosen or ids}    # no usable reply: search everything
