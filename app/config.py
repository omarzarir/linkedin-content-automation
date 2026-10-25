"""Runtime configuration, read from environment variables on every call.

Reading the environment lazily (instead of at import time) keeps the tests
simple: they can change variables with ``monkeypatch.setenv`` and the next
request sees the new values.  Nothing secret is ever given a default value.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _float(name: str, default: float, low: float, high: float) -> float:
    try:
        value = float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, value))


@dataclass(frozen=True)
class Settings:
    # --- guardrails -------------------------------------------------------
    confidence_threshold: float
    dry_run_default: bool
    enable_linkedin_publishing: bool
    publish_mode: str  # "mock" (default) or "linkedin"

    # --- storage ----------------------------------------------------------
    log_db_path: str
    slack_outbox_path: str

    # --- Slack (optional) -------------------------------------------------
    slack_webhook_url: str

    # --- LLM (optional; empty provider = deterministic mode) --------------
    llm_provider: str  # "" / "none" or "openai_compatible"
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_timeout: float

    # --- LinkedIn (optional; only used when PUBLISH_MODE=linkedin) --------
    linkedin_access_token: str
    linkedin_author_urn: str
    linkedin_api_version: str


def get_settings() -> Settings:
    return Settings(
        confidence_threshold=_float("CONFIDENCE_THRESHOLD", 0.80, 0.0, 1.0),
        dry_run_default=_bool("DRY_RUN", True),
        enable_linkedin_publishing=_bool("ENABLE_LINKEDIN_PUBLISHING", False),
        publish_mode=os.getenv("PUBLISH_MODE", "mock").strip().lower() or "mock",
        log_db_path=os.getenv("LOG_DB_PATH", "data/execution_log.db"),
        slack_outbox_path=os.getenv("SLACK_OUTBOX_PATH", "data/slack_outbox.jsonl"),
        slack_webhook_url=os.getenv("SLACK_WEBHOOK_URL", "").strip(),
        llm_provider=os.getenv("LLM_PROVIDER", "").strip().lower(),
        llm_base_url=os.getenv("LLM_BASE_URL", "").strip().rstrip("/"),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_model=os.getenv("LLM_MODEL", "").strip(),
        llm_timeout=_float("LLM_TIMEOUT_SECONDS", 30.0, 1.0, 300.0),
        linkedin_access_token=os.getenv("LINKEDIN_ACCESS_TOKEN", "").strip(),
        linkedin_author_urn=os.getenv("LINKEDIN_AUTHOR_URN", "").strip(),
        linkedin_api_version=os.getenv("LINKEDIN_API_VERSION", "").strip(),
    )
