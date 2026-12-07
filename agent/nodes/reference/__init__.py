# agent/nodes/reference — the reference lane: search the standards and vendor guides
#
# Its steps, in order: knowledge_categorizer -> tree_navigator -> section_selection -> content_retrieval.
# A retry (agent/nodes/retry_search.py) runs the lane again from tree_navigator.
