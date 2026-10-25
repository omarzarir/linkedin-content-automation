"""Optional LLM access (OpenAI-compatible chat completions).

``complete`` returns ``None`` whenever the LLM is not configured or anything
goes wrong, so callers can fall back to the deterministic agents.  Error
messages never include URLs or keys.
"""

from __future__ import annotations

import logging
from typing import Optional

import httpx

from app.config import get_settings

logger = logging.getLogger("linkedin.llm")


def llm_enabled() -> bool:
    s = get_settings()
    return (
        s.llm_provider == "openai_compatible"
        and bool(s.llm_base_url)
        and bool(s.llm_api_key)
        and bool(s.llm_model)
    )


def complete(system: str, prompt: str) -> Optional[str]:
    """Return the model's text, or None (not configured / provider failure)."""
    if not llm_enabled():
        return None
    s = get_settings()
    try:
        response = httpx.post(
            f"{s.llm_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {s.llm_api_key}"},
            json={
                "model": s.llm_model,
                "temperature": 0.4,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=s.llm_timeout,
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"]
        return text.strip() if isinstance(text, str) and text.strip() else None
    except Exception as exc:  # noqa: BLE001 - fail safe, fall back to deterministic mode
        logger.warning("LLM call failed (%s); using deterministic fallback", type(exc).__name__)
        return None
