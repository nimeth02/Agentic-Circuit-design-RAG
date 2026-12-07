# agent/nodes — one file per step of the graph (agent/graph.py sets the order)
#
# Here are the steps before and after the lanes: query_analyzer, evidence_evaluation and
# retry_search. Each lane's steps are in a folder of their own:
#   reference/   knowledge_categorizer, tree_navigator, section_selection, content_retrieval
#   examples/    example_navigator, example_selection, example_files
#   errors/      errors_retrieval
#
# Every node is run(state, llm, retriever) and returns only the state keys it changes.
