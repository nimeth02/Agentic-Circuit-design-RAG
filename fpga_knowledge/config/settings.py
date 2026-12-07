# fpga_knowledge/config/settings.py — settings, read from the environment / repo-root .env
#
# Everything has a working default; the pipeline needs no configuration to run.
# No LLM settings live here: every LLM call goes through service/llm_service.py,
# which owns the provider, base URL and model.

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = REPO_ROOT / "fpga_knowledge"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    kb_output_dir: Path = PACKAGE_ROOT / "data" / "output"
    kb_examples_dir: Path = PACKAGE_ROOT / "data" / "examples"   # code examples: one raw project folder each
    kb_errors_dir: Path = PACKAGE_ROOT / "data" / "errors"       # known errors and their fixes, in the tree format

    # Optional summarisation. Extraction never depends on it.
    summary_enabled: bool = False
    summary_min_chars: int = 400      # sections shorter than this are not worth summarising
    summary_max_chars: int = 24000    # longer sections are summarised from a marked excerpt

    # Validation thresholds.
    min_text_coverage: float = 0.99   # share of PDF words that must land in a section
    large_section_chars: int = 40000  # sections above this are reported, never split blindly


@lru_cache
def get_settings() -> Settings:
    return Settings()
