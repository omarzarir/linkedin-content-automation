"""FastAPI entry point.  Run with:  uvicorn main:app --host 127.0.0.1 --port 8000"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query

load_dotenv()  # reads .env if present; real environment variables always win

from app import __version__, db, guardrails, notify, publisher  # noqa: E402
from app.agents import AgentGroup  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.schemas import (  # noqa: E402
    LinkedInRequest, LinkedInResponse, LogRecord, PublishRequest, SlackNotifyRequest,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("linkedin.api")

app = FastAPI(
    title="FinEdge LinkedIn Content Automation API",
    version=__version__,
    description="Lightweight AutoGen-style multi-agent service (Ideation, Drafting, Hashtag, Validation). "
                "Not the Microsoft AutoGen framework.",
)
agent_group = AgentGroup()


@app.get("/health")
def health() -> dict:
    s = get_settings()
    return {
        "status": "ok",
        "service": "linkedin-content-automation",
        "version": __version__,
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "confidence_threshold": s.confidence_threshold,
        "publishing_enabled": s.enable_linkedin_publishing,
        "publish_mode": s.publish_mode,
        "slack_configured": bool(s.slack_webhook_url),
    }


@app.post("/linkedin", response_model=LinkedInResponse)
def generate_linkedin_post(req: LinkedInRequest) -> LinkedInResponse:
    request_id = str(uuid.uuid4())
    try:
        run = agent_group.run(req)
        results = guardrails.validate(req, run.ideas, run.selected, run.draft, run.hashtags)
        score, explanation = guardrails.compute_confidence(results)
    except Exception as exc:  # noqa: BLE001
        logger.exception("generation failed for %s", request_id)
        db.insert_log({"request_id": request_id, "stage": "generate", "topic": req.topic,
                       "validation_status": "error", "dry_run": req.dry_run, "route": "none",
                       "error_details": f"{type(exc).__name__}: {exc}"})
        raise HTTPException(status_code=500, detail={"request_id": request_id, "error": "generation_failed"})

    status = "success" if results.passed else "validation_failed"
    warnings = list(run.warnings)
    if not results.passed:
        failed = [c.name for c in results.checks if not c.passed]
        warnings.append(f"Validation checks failed: {', '.join(failed)}")
    db.insert_log({"request_id": request_id, "stage": "generate", "topic": req.topic, "draft": run.draft,
                   "confidence_score": score, "validation_status": "passed" if results.passed else "failed",
                   "dry_run": req.dry_run, "route": "none", "publishing_status": "not_attempted"})
    return LinkedInResponse(
        request_id=request_id, status=status, mode=run.mode,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        ideas=run.ideas, selected_idea=run.selected, draft=run.draft,
        confidence_score=score, confidence_explanation=explanation, hashtags=run.hashtags,
        validation_results=results, warnings=warnings, agent_trace=run.trace,
    )


@app.post("/log", status_code=201)
def write_log(record: LogRecord) -> dict:
    row_id = db.insert_log(record.model_dump())
    return {"logged": True, "id": row_id, "request_id": record.request_id}


@app.get("/logs")
def read_logs(limit: int = Query(20, ge=1, le=200), request_id: str | None = None) -> dict:
    rows = db.list_logs(limit, request_id)
    return {"count": len(rows), "items": rows}


@app.post("/notify/slack")
def notify_slack(req: SlackNotifyRequest) -> dict:
    result = notify.send_slack(req)
    if result["delivery"] == "failed":
        raise HTTPException(status_code=502, detail={"request_id": req.request_id, **result})
    return {"request_id": req.request_id, "route": req.route, "publishing_status": "not_attempted", **result}


@app.post("/publish")
def publish_post(req: PublishRequest) -> dict:
    settings = get_settings()
    try:
        result = publisher.publish(req, settings)
    except httpx.HTTPStatusError as exc:
        # Typical causes: 401 (expired/invalid token), 403 (missing permission), 422/400 (bad payload/version)
        raise HTTPException(status_code=502, detail={
            "request_id": req.request_id, "publishing_status": "failed",
            "detail": f"LinkedIn returned HTTP {exc.response.status_code}"})
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail={
            "request_id": req.request_id, "publishing_status": "failed",
            "detail": f"LinkedIn request error: {type(exc).__name__}"})
    return result
