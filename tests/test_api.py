"""Integration tests: HTTP contract of the FastAPI service (uses FastAPI TestClient)."""
import pytest

RESPONSE_KEYS = {
    "request_id", "status", "mode", "generated_at", "ideas", "selected_idea", "draft",
    "confidence_score", "confidence_explanation", "hashtags", "validation_results",
    "warnings", "agent_trace",
}


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["publishing_enabled"] is False  # safe default
    assert body["publish_mode"] == "mock"


def test_swagger_docs_available(client):
    assert client.get("/docs").status_code == 200
    assert "/linkedin" in client.get("/openapi.json").json()["paths"]


def test_valid_request_returns_full_structure(client, payload):
    r = client.post("/linkedin", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert RESPONSE_KEYS <= set(body)
    assert body["status"] == "success"
    assert body["mode"] == "deterministic"
    assert len(body["ideas"]) >= 3
    assert body["selected_idea"] in body["ideas"]
    assert 0.0 <= body["confidence_score"] <= 1.0
    assert 3 <= len(body["hashtags"]) <= 5 and all(h.startswith("#") for h in body["hashtags"])
    assert body["draft"].strip()


def test_agent_trace_shows_handoffs(client, payload):
    trace = client.post("/linkedin", json=payload).json()["agent_trace"]
    senders = [m["sender"] for m in trace]
    assert senders[1] == "IdeationAgent" and "DraftingAgent" in senders and "HashtagAgent" in senders
    assert [m["step"] for m in trace] == list(range(1, len(trace) + 1))


def test_deterministic_output_is_repeatable(client, payload):
    a = client.post("/linkedin", json=payload).json()
    b = client.post("/linkedin", json=payload).json()
    assert a["draft"] == b["draft"] and a["hashtags"] == b["hashtags"]
    assert a["request_id"] != b["request_id"]


@pytest.mark.parametrize("missing", ["brand_name", "topic", "objective", "target_audience", "brand_voice", "industry"])
def test_missing_required_field_gives_422(client, payload, missing):
    payload.pop(missing)
    r = client.post("/linkedin", json=payload)
    assert r.status_code == 422
    assert any(missing in err["loc"] for err in r.json()["detail"])


def test_invalid_types_give_422(client, payload):
    payload["dry_run"] = "maybe"
    payload["content_constraints"] = "not a list"
    r = client.post("/linkedin", json=payload)
    assert r.status_code == 422


def test_empty_and_blank_strings_rejected(client, payload):
    payload["topic"] = ""
    assert client.post("/linkedin", json=payload).status_code == 422
    payload["topic"] = "   "
    assert client.post("/linkedin", json=payload).status_code == 422


def test_excessively_long_content_rejected(client, payload):
    payload["context"] = "x" * 2001
    assert client.post("/linkedin", json=payload).status_code == 422
    payload["context"] = ""
    payload["topic"] = "t" * 201
    assert client.post("/linkedin", json=payload).status_code == 422


def test_unknown_field_rejected(client, payload):
    payload["surprise"] = 1
    assert client.post("/linkedin", json=payload).status_code == 422


def test_generation_is_logged(client, payload):
    rid = client.post("/linkedin", json=payload).json()["request_id"]
    rows = client.get("/logs", params={"request_id": rid}).json()["items"]
    assert len(rows) == 1 and rows[0]["stage"] == "generate" and rows[0]["validation_status"] == "passed"


def test_log_endpoint_success_and_redaction(client):
    secret = "https://hooks.slack.com/services/T000/B000/XXXXXXXX"
    r = client.post("/log", json={"request_id": "r-1", "topic": "t", "draft": "d", "confidence_score": 0.9,
                                  "validation_status": "passed", "dry_run": True, "approval_status": "pending",
                                  "route": "slack_dry_run", "publishing_status": "not_attempted",
                                  "error_details": f"failed calling {secret} with token=abc123"})
    assert r.status_code == 201
    row = client.get("/logs", params={"request_id": "r-1"}).json()["items"][0]
    assert "hooks.slack.com" not in row["error_details"] and "abc123" not in row["error_details"]
    assert row["route"] == "slack_dry_run" and row["dry_run"] == 1


def test_log_endpoint_validates_input(client):
    assert client.post("/log", json={"topic": "no request id"}).status_code == 422
    assert client.post("/log", json={"request_id": "x", "confidence_score": 7}).status_code == 422


def test_microservice_error_is_logged_and_returns_500(client, payload, monkeypatch):
    import main

    def boom(_req):
        raise RuntimeError("agent exploded")

    monkeypatch.setattr(main.agent_group, "run", boom)
    r = client.post("/linkedin", json=payload)
    assert r.status_code == 500
    rows = client.get("/logs").json()["items"]
    assert rows[0]["validation_status"] == "error" and "agent exploded" in rows[0]["error_details"]


def test_llm_failure_falls_back_to_deterministic(client, payload, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")  # nothing listens here
    monkeypatch.setenv("LLM_API_KEY", "test-not-a-real-key")
    monkeypatch.setenv("LLM_MODEL", "x")
    body = client.post("/linkedin", json=payload).json()
    assert body["mode"] == "deterministic"
    assert any("fallback" in w for w in body["warnings"])


def test_llm_path_used_when_provider_answers(client, payload, monkeypatch):
    import app.llm as llm
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_BASE_URL", "http://example.invalid/v1")
    monkeypatch.setenv("LLM_API_KEY", "test-not-a-real-key")
    monkeypatch.setenv("LLM_MODEL", "x")

    def fake(system, prompt):
        if "JSON array" in prompt:
            return '[{"title":"Idea A about payments","angle":"explainer","rationale":"r"},' \
                   '{"title":"Second distinct concept on audit trails","angle":"checklist","rationale":"r"}]'
        return ("Secure digital payments for SMEs matter to CFOs and finance leaders. " * 6 +
                "\n\nWhat is your view?\n\n— FinEdge Mumbai")

    monkeypatch.setattr(llm, "complete", fake)
    body = client.post("/linkedin", json=payload).json()
    assert body["mode"] == "llm" and body["ideas"][0]["title"] == "Idea A about payments"
