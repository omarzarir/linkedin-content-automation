"""Slack notification service.

Delivery is reported honestly:
    delivered     - Slack answered HTTP 200 "ok"
    local_outbox  - no webhook configured; the message was written to a local JSONL file
    failed        - webhook configured but the call failed (the webhook URL is never echoed)
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict

import httpx

from app.config import get_settings
from app.schemas import SlackNotifyRequest

ROUTE_LABELS = {
    "slack_dry_run": "DRY RUN - draft for review",
    "slack_awaiting_approval": "Awaiting human approval",
    "review_low_confidence": "Below confidence threshold - needs revision",
}


def build_message(req: SlackNotifyRequest) -> str:
    label = ROUTE_LABELS.get(req.route, req.route)
    return (
        f":memo: *DRAFT - human review required* ({label})\n"
        f"*Brand:* {req.brand_name or 'n/a'}\n"
        f"*Topic:* {req.topic or 'n/a'}\n"
        f"*Confidence:* {req.confidence_score:.2f}   *Validation:* {req.validation_status}\n"
        f"*Request ID:* `{req.request_id}`\n"
        f"*Draft:*\n```{req.draft}```\n"
        f"*Hashtags:* {' '.join(req.hashtags) or 'none'}\n"
        "_This content has NOT been published to LinkedIn._"
    )


def send_slack(req: SlackNotifyRequest) -> Dict[str, Any]:
    settings = get_settings()
    text = build_message(req)

    if not settings.slack_webhook_url:
        path = settings.slack_outbox_path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "request_id": req.request_id, "route": req.route, "text": text,
            }) + "\n")
        return {"delivery": "local_outbox",
                "detail": "SLACK_WEBHOOK_URL not set; message saved to local outbox (not sent to Slack)"}

    try:
        response = httpx.post(settings.slack_webhook_url, json={"text": text}, timeout=10.0)
    except Exception as exc:  # noqa: BLE001 - never leak the URL in an error message
        return {"delivery": "failed", "detail": f"Slack request error: {type(exc).__name__}"}
    if response.status_code == 200 and response.text.strip() == "ok":
        return {"delivery": "delivered", "detail": "Slack accepted the message"}
    return {"delivery": "failed", "detail": f"Slack returned HTTP {response.status_code}"}
