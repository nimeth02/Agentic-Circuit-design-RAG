# agent/helpers.py — the few things every node shares

from __future__ import annotations

import json
import re


def get_agent_llm():
    """The agent's model from service.llm_service, and its name. The provider is
    LLM_PROVIDER_AGENT if set, else LLM_PROVIDER. Section text is sent to this model."""
    from service.llm_service import get_llm, get_llm_config, provider_for

    config = get_llm_config(provider_for("agent"))
    return get_llm(config.provider), config.model


def ask(llm, prompt: str) -> str:
    """The model's reply as text, without its <think> block."""
    return re.sub(r"<think>.*?</think>", "", str(llm.invoke(prompt).content), flags=re.S).strip()


def ask_json(llm, prompt: str) -> dict:
    """The JSON object in the model's reply, or {} if there is none."""
    reply = ask(llm, prompt)
    try:
        data = json.loads(reply[reply.find("{"):reply.rfind("}") + 1])
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


MESSAGE_CODE = r"\[[A-Za-z]\w* \w+-\d+\]"     # a tool message code as it is printed: [Synth 8-327], [DRC NSTD-1]


def read_section(retriever, node_id: str, max_chars: int) -> dict | None:
    """One section as the result carries it: id, number, title, pages and its original
    text, cut at max_chars. None when the section has no text of its own."""
    section = retriever.get_section(node_id)
    text = retriever.get_section_content(node_id)[:max_chars]
    if not text.strip():
        return None
    return {"node_id": node_id, "number": section["section_number"], "title": section["title"],
            "pages": [section["page_start"], section["page_end"]], "text": text}


def line(section: dict) -> str:
    """One section as the model sees it: id | number | title | pages."""
    return f"{section['node_id']} | {section['section_number'] or '-'} | {section['title']} | p.{section['page_start']}-{section['page_end']}"
