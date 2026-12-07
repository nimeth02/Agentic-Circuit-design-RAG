# service/llm_service.py — chat model for the configured provider (Ollama or OpenRouter)
#
# Both providers speak the OpenAI-compatible API, so either one is reached
# through langchain_openai.ChatOpenAI. LLM_PROVIDER in the repo-root .env
# decides which ("ollama" or "openrouter"); switching is that one line.
# One role can differ: LLM_PROVIDER_<ROLE> (e.g. LLM_PROVIDER_AGENT=ollama)
# overrides it for code that asks for that role. LLM_MODEL_<ROLE> (e.g.
# LLM_MODEL_JUDGE=gpt-oss:120b) gives that role another model, read with model_for(role).
#
# Usage:
#     from service.llm_service import get_llm, provider_for
#     reply = get_llm().invoke("What is a setup-time violation?")          # default provider
#     reply = get_llm(provider_for("agent")).invoke(...)                   # role's provider
#
# Smoke test:  python -m service.llm_service [role]
#
# Nothing is validated at import time: modules may import this without ever
# calling the LLM. Env is checked when a client is first requested.

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

REPO_ROOT = Path(__file__).resolve().parents[1]

# Explicit path so it works regardless of the current working directory.
load_dotenv(dotenv_path=REPO_ROOT / ".env", override=False)

PROVIDERS = ("ollama", "openrouter")
APP_TITLE = "Agentic Hardware RAG"


@dataclass(frozen=True)
class LLMConfig:
    provider: str                 # "ollama" or "openrouter"
    base_url: str                 # OpenAI-compatible root, ending in /v1
    api_key: str
    model: str
    timeout: float                # seconds before one request gives up
    extra_headers: dict[str, str] = field(default_factory=dict)
    extra_body: dict = field(default_factory=dict)  # provider-specific request options


_configs: dict[str, LLMConfig] = {}     # provider -> config
_llms: dict[str, ChatOpenAI] = {}       # provider -> shared client


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _v1(base: str) -> str:
    # Accept both http://host:11434 and http://host:11434/v1.
    base = base.rstrip("/")
    return base if base.endswith("/v1") else base + "/v1"


def _require(provider: str, **values: str) -> None:
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise RuntimeError(
            f"Missing required env var(s) for LLM_PROVIDER='{provider}': {', '.join(missing)}. "
            f"Set them in {REPO_ROOT / '.env'}."
        )


def provider_for(role: str | None = None) -> str:
    """The provider a role uses: LLM_PROVIDER_<ROLE> if set (e.g.
    LLM_PROVIDER_AGENT=ollama), else LLM_PROVIDER. Lets one part of the
    app use a cloud model while the rest stays on the local one."""
    provider = (_env(f"LLM_PROVIDER_{role.upper()}") if role else "") or _env("LLM_PROVIDER", "ollama")
    provider = provider.lower()
    if provider not in PROVIDERS:
        raise RuntimeError(
            f"LLM provider '{provider}' is not supported. Use one of: {', '.join(PROVIDERS)}."
        )
    return provider


def model_for(role: str) -> str:
    """The model a role uses: LLM_MODEL_<ROLE> if set (e.g. LLM_MODEL_JUDGE=gpt-oss:120b
    for the evaluation's judge), else the model of the role's provider. Lets one role use
    another model of the same provider; pass it as get_llm(provider_for(role), model=...)."""
    return _env(f"LLM_MODEL_{role.upper()}") or get_llm_config(provider_for(role)).model


def get_llm_config(provider: str | None = None) -> LLMConfig:
    """Read and validate a provider's settings from the environment
    (default: the provider LLM_PROVIDER names)."""
    provider = provider or provider_for()
    if provider in _configs:
        return _configs[provider]

    timeout = float(_env("LLM_TIMEOUT_SECONDS", "300"))

    if provider == "openrouter":
        api_key = _env("OPENROUTER_API_KEY")
        model = _env("OPENROUTER_MODEL")
        _require(provider, OPENROUTER_API_KEY=api_key, OPENROUTER_MODEL=model)
        # Reasoning models think for thousands of tokens before answering
        # (minutes per call). Off unless OPENROUTER_REASONING says otherwise.
        reasoning_on = _env("OPENROUTER_REASONING", "off").lower() in ("on", "true", "1")
        config = LLMConfig(
            provider=provider,
            base_url=_v1(_env("OPENROUTER_API_BASE", "https://openrouter.ai/api")),
            api_key=api_key,
            model=model,
            timeout=timeout,
            extra_headers={"X-Title": APP_TITLE},  # app name in the OpenRouter dashboard
            extra_body={} if reasoning_on else {"reasoning": {"enabled": False}},
        )
    elif provider == "ollama":
        api_base = _env("OLLAMA_API_BASE")
        model = _env("LLM_MODEL")
        _require(provider, OLLAMA_API_BASE=api_base, LLM_MODEL=model)
        config = LLMConfig(
            provider=provider,
            base_url=_v1(api_base),
            api_key="ollama",  # Ollama ignores it, but the OpenAI SDK needs a non-empty string.
            model=model,
            timeout=timeout,
        )
    else:
        raise RuntimeError(f"LLM provider '{provider}' is not supported. Use one of: {', '.join(PROVIDERS)}.")
    _configs[provider] = config
    return config


def _build(provider: str | None = None, **overrides) -> ChatOpenAI:
    config = get_llm_config(provider)
    params = dict(
        base_url=config.base_url,
        api_key=config.api_key,
        model=config.model,
        default_headers=config.extra_headers or None,
        extra_body=config.extra_body or None,
        timeout=config.timeout,
        temperature=0,
    )
    params.update(overrides)
    return ChatOpenAI(**params)


def get_llm(provider: str | None = None, **overrides) -> ChatOpenAI:
    """Return the chat model for a provider (default: LLM_PROVIDER; pass
    provider_for("agent") etc. for a role-specific choice).

    Without overrides the client is cached and shared per provider. Keyword
    overrides (e.g. temperature=0.2, model="...") build a fresh client instead.
    """
    provider = provider or provider_for()
    if overrides:
        return _build(provider, **overrides)
    if provider not in _llms:
        _llms[provider] = _build(provider)
    return _llms[provider]


def reset() -> None:
    """Forget the cached configs and clients (after changing env, or in tests)."""
    _configs.clear()
    _llms.clear()


if __name__ == "__main__":
    import sys

    role = sys.argv[1] if len(sys.argv) > 1 else None   # e.g. `python -m service.llm_service agent`
    cfg = get_llm_config(provider_for(role))
    print(f"role={role or 'default'}  provider={cfg.provider}  model={cfg.model}  base_url={cfg.base_url}")
    print(get_llm(cfg.provider).invoke("Reply with exactly: ok").content)
