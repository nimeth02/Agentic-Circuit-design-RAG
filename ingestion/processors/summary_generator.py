# ingestion/processors/summary_generator.py — optional per-section summaries
#
# Every LLM call goes through service/llm_service.py (the repo's single LLM
# gateway). Because section text is copyrighted source material, this module
# refuses to run unless that service is configured for the local Ollama
# provider. Summaries are stored apart from the extracted text, each tagged
# as generated, with the hash of the text it was made from.

from __future__ import annotations

import hashlib
import json
import re

from fpga_knowledge.config import Settings, get_settings
from fpga_knowledge.models import DocumentTree, Node, NodeType
from fpga_knowledge.storage import DocumentStore, body_text
from ingestion.processors.hierarchy_builder import local_id

SUMMARY_MARKER = "generated_summary"
NO_CONTENT = "NO TECHNICAL CONTENT"

PROMPT = """You are summarising one section of a technical document for an engineering knowledge base.

Document: {document}
Section: {number} {title}

Rules:
- Use only the text between the SECTION markers. Do not add rules, requirements, values or examples that are not in it.
- Start with the section number and title.
{focus}
- Keep technical terms, identifiers and keywords exactly as written.
- End with one line "Concepts:" listing the key terms this section defines or relies on.
- Write 3 to 8 sentences of plain prose. If the text has no technical content (a title page, a list of names, a table of contents), reply exactly: {no_content}

<<<SECTION
{content}
SECTION>>>
"""

# What a summary has to carry over depends on what the document is for: a standard
# states rules, a vendor guide shows code. Chosen by document_type, the same switch
# the pipeline uses for clause or chapter naming.
FOCUS_RULES = ("- Keep normative words (shall, shall not, should, may, must) exactly as the text uses them; "
               "never strengthen or weaken them.")
FOCUS_CODE = ("- For each code snippet (VHDL, Verilog, Tcl, XDC), say what it shows or does and name the constructs, "
              "attributes, commands and options it uses. Do not copy the code.")


def _local_llm():
    """The repo's LLM, provided it is the local provider."""
    from service.llm_service import get_llm, get_llm_config

    config = get_llm_config()
    if config.provider != "ollama":
        raise RuntimeError(
            f"LLM_PROVIDER is '{config.provider}'. Section text is only ever sent to a local model; "
            "set LLM_PROVIDER=ollama to summarise."
        )
    return get_llm(), config.model


def summarize_document(storage: DocumentStore, document_id: str, settings: Settings | None = None,
                       llm=None, model: str = "", limit: int | None = None,
                       top_level_only: bool = False) -> dict[str, int]:
    """Summarise each section of a processed document, one at a time, and record
    summary_ref on its node. Existing summaries made from unchanged text with the
    same model are kept. `llm` (anything with .invoke(prompt).content) and `model`
    may be injected; by default the repo's LLM service is used. `top_level_only`
    summarises just the chapter-level sections: the top-level nodes that are not
    front matter, the ones a chapter is picked by."""
    settings = settings or get_settings()
    if llm is None:
        llm, model = _local_llm()
    tree = storage.load_tree(document_id)
    focus = FOCUS_RULES if "standard" in tree.document_type else FOCUS_CODE
    counts = {"summarised": 0, "skipped_short": 0, "reused": 0, "no_content": 0, "truncated": 0}
    done = 0
    chapters = [node for node in tree.children if node.node_type is not NodeType.FRONT_MATTER]
    for node in chapters if top_level_only else tree.walk():
        if limit is not None and done >= limit:
            break
        if not node.content_ref:
            continue
        content = body_text(storage.read_text(document_id, node.content_ref))
        if len(content) < settings.summary_min_chars:
            counts["skipped_short"] += 1
            continue
        source_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        ref = f"summaries/{local_id(node.node_id)}.md"
        existing = _front_matter(storage.read_text(document_id, ref)) if storage.exists(document_id, ref) else {}
        if existing.get("source_sha256") == source_hash and existing.get("model") == model:
            node.summary_ref = ref
            counts["reused"] += 1
            continue
        excerpt = content[: settings.summary_max_chars]
        truncated = len(excerpt) < len(content)
        counts["truncated"] += truncated
        prompt = PROMPT.format(document=tree.title, number=node.section_number or "", title=node.title,
                               focus=focus, content=excerpt, no_content=NO_CONTENT)
        summary = clean(str(llm.invoke(prompt).content))
        done += 1
        if summary.strip().upper().startswith(NO_CONTENT):
            counts["no_content"] += 1
            continue
        storage.write_text(document_id, ref, _render(node, tree, summary, model, source_hash, truncated))
        node.summary_ref = ref
        counts["summarised"] += 1
    storage.save(document_id, tree)
    return counts


def clean(text: str) -> str:
    """Drop a reasoning model's <think> block and surrounding whitespace."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def _render(node: Node, tree: DocumentTree, summary: str, model: str, source_hash: str, truncated: bool) -> str:
    fields = {
        "node_id": node.node_id, "section_number": node.section_number, "title": node.title,
        "content_type": SUMMARY_MARKER, "model": model, "source_ref": node.content_ref,
        "source_sha256": source_hash, "source_truncated": truncated,
        "note": "LLM-generated. Not source text: verify against the section file before relying on it.",
    }
    lines = [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v is not None]
    return "---\n" + "\n".join(lines) + "\n---\n\n" + summary + "\n"


def _front_matter(text: str) -> dict:
    if not text.startswith("---\n"):
        return {}
    head = text[4: text.find("\n---\n", 4)]
    out = {}
    for line in head.splitlines():
        key, _, value = line.partition(": ")
        try:
            out[key] = json.loads(value)
        except ValueError:
            out[key] = value
    return out
