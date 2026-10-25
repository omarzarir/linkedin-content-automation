"""Publishing service, deliberately separate from content generation.

``evaluate_gates`` is the single source of truth for "may this post leave the
building?".  Every gate must pass.  A high confidence score on its own can
never publish: ``human_approved`` and ``dry_run == False`` are mandatory.

Modes (PUBLISH_MODE):
    mock     - default.  Returns a clearly marked SIMULATED result.  Nothing is sent anywhere.
    linkedin - calls LinkedIn's Posts API (POST /rest/posts).  Requires an access token with
               w_member_social (or an organisation permission), an author URN and an API version.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List

import httpx

from app.config import Settings
from app.schemas import PublishRequest

LINKEDIN_POSTS_URL = "https://api.linkedin.com/rest/posts"
_RESERVED = re.compile(r"([|{}@\[\]()<>#\\*_~])")
_HASHTAG = re.compile(r"^#([A-Za-z][A-Za-z0-9]{1,29})$")


def evaluate_gates(req: PublishRequest, settings: Settings) -> List[str]:
    """Return the list of blocking reasons (empty list = allowed to publish)."""
    reasons: List[str] = []
    if not settings.enable_linkedin_publishing:
        reasons.append("publishing_disabled")
    if req.dry_run:
        reasons.append("dry_run_enabled")
    if not req.human_approved:
        reasons.append("human_approval_missing")
    if not req.validation_passed:
        reasons.append("validation_failed")
    if req.confidence_score < settings.confidence_threshold:
        reasons.append("confidence_below_threshold")
    if not req.draft.strip():
        reasons.append("empty_draft")
    if settings.publish_mode not in {"mock", "linkedin"}:
        reasons.append("invalid_publish_mode")
    elif settings.publish_mode == "linkedin":
        if not settings.linkedin_access_token:
            reasons.append("missing_linkedin_access_token")
        if not settings.linkedin_author_urn:
            reasons.append("missing_linkedin_author_urn")
        if not settings.linkedin_api_version:
            reasons.append("missing_linkedin_api_version")
    return reasons


def to_little_text(draft: str, hashtags: List[str]) -> str:
    """Escape reserved characters and express hashtags using LinkedIn's little-text template."""
    body = _RESERVED.sub(r"\\\1", draft.strip())
    tags = []
    for tag in hashtags:
        m = _HASHTAG.match(tag)
        if m:
            tags.append("{hashtag|\\#|" + m.group(1) + "}")
    return body + ("\n\n" + " ".join(tags) if tags else "")


def publish(req: PublishRequest, settings: Settings) -> Dict[str, Any]:
    """Return a result dict.  Raises httpx errors only for a real LinkedIn call that failed."""
    base = {"request_id": req.request_id, "route": req.route}
    reasons = evaluate_gates(req, settings)
    if reasons:
        return {**base, "publishing_status": "blocked", "simulated": False, "blocked_reasons": reasons}

    if settings.publish_mode == "mock":
        return {**base, "publishing_status": "simulated", "simulated": True, "blocked_reasons": [],
                "post_id": f"MOCK-{uuid.uuid4().hex[:12]}",
                "detail": "SIMULATED publish. Nothing was sent to LinkedIn."}

    payload = {
        "author": settings.linkedin_author_urn,
        "commentary": to_little_text(req.draft, req.hashtags),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    headers = {
        "Authorization": f"Bearer {settings.linkedin_access_token}",
        "LinkedIn-Version": settings.linkedin_api_version,
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json",
    }
    response = httpx.post(LINKEDIN_POSTS_URL, headers=headers, json=payload, timeout=20.0)
    response.raise_for_status()  # expected: 201 Created
    return {**base, "publishing_status": "published", "simulated": False, "blocked_reasons": [],
            "post_id": response.headers.get("x-restli-id", ""), "detail": "Published via LinkedIn Posts API"}
