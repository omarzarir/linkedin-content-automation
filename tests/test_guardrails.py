"""Guardrail tests: approval gate, publishing service, Slack service, and a simulated workflow."""
import json

import httpx
import pytest

from app.config import get_settings
from app.publisher import evaluate_gates, to_little_text
from app.schemas import PublishRequest


def pub_payload(**over):
    base = {"request_id": "r1", "draft": "A valid draft.", "hashtags": ["#Fintech"], "confidence_score": 0.95,
            "validation_passed": True, "dry_run": False, "human_approved": True}
    base.update(over)
    return base


def enable(monkeypatch, mode="mock"):
    monkeypatch.setenv("ENABLE_LINKEDIN_PUBLISHING", "true")
    monkeypatch.setenv("PUBLISH_MODE", mode)


# ---- unit: gate logic ------------------------------------------------------
def test_gates_default_block_everything():
    reasons = evaluate_gates(PublishRequest(**pub_payload()), get_settings())
    assert reasons == ["publishing_disabled"]


@pytest.mark.parametrize("override,reason", [
    ({"dry_run": True}, "dry_run_enabled"),
    ({"human_approved": False}, "human_approval_missing"),
    ({"validation_passed": False}, "validation_failed"),
    ({"confidence_score": 0.5}, "confidence_below_threshold"),
    ({"draft": "  "}, "empty_draft"),
])
def test_each_gate_blocks_independently(monkeypatch, override, reason):
    enable(monkeypatch)
    assert reason in evaluate_gates(PublishRequest(**pub_payload(**override)), get_settings())


def test_all_gates_pass_in_mock_mode(monkeypatch):
    enable(monkeypatch)
    assert evaluate_gates(PublishRequest(**pub_payload()), get_settings()) == []


def test_linkedin_mode_requires_credentials(monkeypatch):
    enable(monkeypatch, "linkedin")
    reasons = evaluate_gates(PublishRequest(**pub_payload()), get_settings())
    assert {"missing_linkedin_access_token", "missing_linkedin_author_urn", "missing_linkedin_api_version"} <= set(reasons)


def test_little_text_escaping_and_hashtag_template():
    out = to_little_text("Cost (est.) *fast* #1 | a_b", ["#Fintech", "bad tag"])
    assert r"\(est.\)" in out and r"\*fast\*" in out and r"\#1" in out and r"\|" in out and r"a\_b" in out
    assert "{hashtag|\\#|Fintech}" in out and "bad tag" not in out


# ---- integration: /publish -------------------------------------------------
def test_publish_disabled_never_calls_anything(client, monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("network call attempted while publishing disabled")
    monkeypatch.setattr(httpx, "post", forbidden)
    r = client.post("/publish", json=pub_payload())
    assert r.status_code == 200
    assert r.json()["publishing_status"] == "blocked" and "publishing_disabled" in r.json()["blocked_reasons"]


def test_high_confidence_alone_cannot_publish(client, monkeypatch):
    enable(monkeypatch)
    r = client.post("/publish", json=pub_payload(confidence_score=1.0, human_approved=False)).json()
    assert r["publishing_status"] == "blocked" and "human_approval_missing" in r["blocked_reasons"]


def test_dry_run_blocks_even_when_approved(client, monkeypatch):
    enable(monkeypatch)
    r = client.post("/publish", json=pub_payload(dry_run=True)).json()
    assert r["publishing_status"] == "blocked" and "dry_run_enabled" in r["blocked_reasons"]


def test_low_confidence_blocks_publish(client, monkeypatch):
    enable(monkeypatch)
    monkeypatch.setenv("CONFIDENCE_THRESHOLD", "0.9")
    r = client.post("/publish", json=pub_payload(confidence_score=0.85)).json()
    assert "confidence_below_threshold" in r["blocked_reasons"]


def test_mock_publish_is_clearly_simulated(client, monkeypatch):
    enable(monkeypatch)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network in mock mode")))
    r = client.post("/publish", json=pub_payload()).json()
    assert r["publishing_status"] == "simulated" and r["simulated"] is True
    assert r["post_id"].startswith("MOCK-") and "SIMULATED" in r["detail"]


def test_real_mode_sends_expected_request(client, monkeypatch):
    enable(monkeypatch, "linkedin")
    monkeypatch.setenv("LINKEDIN_ACCESS_TOKEN", "test-token-not-real")
    monkeypatch.setenv("LINKEDIN_AUTHOR_URN", "urn:li:person:TEST")
    monkeypatch.setenv("LINKEDIN_API_VERSION", "202601")
    seen = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, headers=headers, body=json)
        return httpx.Response(201, headers={"x-restli-id": "urn:li:share:123"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)
    r = client.post("/publish", json=pub_payload()).json()
    assert r["publishing_status"] == "published" and r["post_id"] == "urn:li:share:123"
    assert seen["url"] == "https://api.linkedin.com/rest/posts"
    assert seen["headers"]["LinkedIn-Version"] == "202601" and seen["headers"]["X-Restli-Protocol-Version"] == "2.0.0"
    assert seen["body"]["author"] == "urn:li:person:TEST" and seen["body"]["lifecycleState"] == "PUBLISHED"


def test_linkedin_authorization_error_returns_502(client, monkeypatch):
    enable(monkeypatch, "linkedin")
    monkeypatch.setenv("LINKEDIN_ACCESS_TOKEN", "expired")
    monkeypatch.setenv("LINKEDIN_AUTHOR_URN", "urn:li:person:TEST")
    monkeypatch.setenv("LINKEDIN_API_VERSION", "202601")
    monkeypatch.setattr(httpx, "post", lambda url, **k: httpx.Response(401, request=httpx.Request("POST", url)))
    r = client.post("/publish", json=pub_payload())
    assert r.status_code == 502 and "401" in r.json()["detail"]["detail"]
    assert "expired" not in r.text


# ---- integration: Slack ----------------------------------------------------
SLACK = {"request_id": "r1", "brand_name": "FinEdge Mumbai", "topic": "T", "draft": "Draft text",
         "hashtags": ["#A", "#B", "#C"], "confidence_score": 0.9, "validation_status": "passed",
         "route": "slack_dry_run", "dry_run": True}


def test_slack_without_webhook_uses_local_outbox(client, isolated_env):
    r = client.post("/notify/slack", json=SLACK)
    assert r.status_code == 200 and r.json()["delivery"] == "local_outbox"
    line = json.loads((isolated_env / "outbox.jsonl").read_text().splitlines()[0])
    for needle in ("FinEdge Mumbai", "Draft text", "#A", "0.90", "r1", "human review required"):
        assert needle in line["text"]


def test_slack_delivery_success_requires_ok_response(client, monkeypatch):
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.invalid/services/FAKE")
    monkeypatch.setattr(httpx, "post", lambda url, **k: httpx.Response(200, text="ok", request=httpx.Request("POST", url)))
    assert client.post("/notify/slack", json=SLACK).json()["delivery"] == "delivered"


def test_slack_failure_is_reported_without_leaking_url(client, monkeypatch):
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.invalid/services/FAKE-SECRET")
    monkeypatch.setattr(httpx, "post", lambda url, **k: httpx.Response(404, text="no_service", request=httpx.Request("POST", url)))
    r = client.post("/notify/slack", json=SLACK)
    assert r.status_code == 502 and r.json()["detail"]["delivery"] == "failed"
    assert "FAKE-SECRET" not in r.text


def test_slack_network_error_is_reported(client, monkeypatch):
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.invalid/services/FAKE-SECRET")

    def raise_err(url, **k):
        raise httpx.ConnectError("boom " + url)

    monkeypatch.setattr(httpx, "post", raise_err)
    r = client.post("/notify/slack", json=SLACK)
    assert r.status_code == 502 and "FAKE-SECRET" not in r.text


# ---- end-to-end (Python simulation of the n8n routing) ---------------------
def simulate_workflow(client, payload, threshold, dry_run, human_approved):
    """Mirrors the n8n node chain: generate -> compose -> threshold IF -> approval IF -> slack/publish -> log."""
    gen = client.post("/linkedin", json={**payload, "dry_run": dry_run}).json()
    ok = gen["confidence_score"] >= threshold and gen["validation_results"]["passed"]
    if not ok:
        route = "review_low_confidence"
    elif (not dry_run) and human_approved:
        route = "publish_attempt"
    else:
        route = "slack_dry_run" if dry_run else "slack_awaiting_approval"
    if route == "publish_attempt":
        result = client.post("/publish", json={
            "request_id": gen["request_id"], "draft": gen["draft"], "hashtags": gen["hashtags"],
            "confidence_score": gen["confidence_score"], "validation_passed": gen["validation_results"]["passed"],
            "dry_run": dry_run, "human_approved": human_approved, "route": route}).json()
    else:
        result = client.post("/notify/slack", json={
            "request_id": gen["request_id"], "brand_name": payload["brand_name"], "topic": payload["topic"],
            "draft": gen["draft"], "hashtags": gen["hashtags"], "confidence_score": gen["confidence_score"],
            "validation_status": "passed" if gen["validation_results"]["passed"] else "failed",
            "route": route, "dry_run": dry_run}).json()
    client.post("/log", json={"request_id": gen["request_id"], "topic": payload["topic"], "draft": gen["draft"],
                              "confidence_score": gen["confidence_score"], "dry_run": dry_run,
                              "approval_status": "approved" if human_approved else "pending", "route": route,
                              "publishing_status": result.get("publishing_status", "not_attempted")})
    return route, result, gen["request_id"]


def test_e2e_dry_run_routes_to_slack(client, payload):
    route, result, rid = simulate_workflow(client, payload, 0.8, True, False)
    assert route == "slack_dry_run" and result["delivery"] == "local_outbox"
    assert client.get("/logs", params={"request_id": rid}).json()["count"] == 2  # generate + workflow rows


def test_e2e_live_without_approval_waits_in_slack(client, payload):
    route, result, _ = simulate_workflow(client, payload, 0.8, False, False)
    assert route == "slack_awaiting_approval" and result["publishing_status"] == "not_attempted"


def test_e2e_low_confidence_never_publishes(client, payload, monkeypatch):
    enable(monkeypatch)
    route, result, _ = simulate_workflow(client, payload, 1.01, False, True)
    assert route == "review_low_confidence" and result["publishing_status"] == "not_attempted"


def test_e2e_fully_approved_publish_is_simulated_in_mock(client, payload, monkeypatch):
    enable(monkeypatch)
    route, result, _ = simulate_workflow(client, payload, 0.8, False, True)
    assert route == "publish_attempt" and result["publishing_status"] == "simulated"


def test_e2e_approved_but_publishing_disabled_is_blocked(client, payload):
    route, result, _ = simulate_workflow(client, payload, 0.8, False, True)
    assert route == "publish_attempt" and result["publishing_status"] == "blocked"
    assert "publishing_disabled" in result["blocked_reasons"]
