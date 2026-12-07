# agent/state.py — the data passed from node to node

from __future__ import annotations

from typing import TypedDict


class RagState(TypedDict, total=False):
    question: str
    topics: list[str]      # query_analyzer
    kind: str              # query_analyzer: instruction, task, error, or unknown
    kind_from: str         # query_analyzer: how the kind was decided: rule, model or fallback
    collections: list[str] # query_analyzer: which of reference, examples, errors to search
    target: str            # query_analyzer: what the request is for: rtl, testbench, test_vectors or other
    documents: list[str]   # knowledge_categorizer: document ids to search
    branches: list[str]    # tree_navigator: top-level section ids to open
    sections: list[str]    # section_selection: section ids to read
    evidence: list[dict]   # content_retrieval: sections read, with their text
    example_request: str   # example_navigator: the request in short, as the examples are chosen by
    example_groups: list[str]  # example_navigator: groups of examples to look in
    example_ids: list[str]     # example_selection: examples to read
    examples_note: str     # example_selection: which examples were chosen and how, or why none
    examples: list[dict]   # example_files: files of the chosen examples, with their text
    errors: list[dict]     # errors_retrieval: the known errors that match, with their text
    errors_note: str       # errors_retrieval: how they were found, or why none
    sufficient: bool       # evidence_evaluation
    missing: str           # evidence_evaluation: what is still needed
    attempts: int          # retry_search: retries done


class ExamplesFound(TypedDict, total=False):
    """What the examples lane hands back to the main graph: only what it found."""
    examples_note: str
    examples: list[dict]
