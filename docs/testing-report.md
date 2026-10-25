# Testing report

**Status legend:** ✅ *Executed* = actually run in the build environment (Python 3.13, FastAPI TestClient, 2026-10-24).
🟡 *Not executed* = depends on your VM / n8n / Slack / LinkedIn; the expected behaviour and the command to verify are given.
Re-run everything yourself and replace the example output with your own before submitting.

## Executed result (build environment)

```
$ python -m pytest -q
76 passed, 1 warning in 1.26s
```
Breakdown: `test_api.py` 21, `test_validation.py` 18, `test_guardrails.py` 25, `test_workflow_structure.py` 12.
The single warning is a Starlette notice about `httpx` in `TestClient`; it is harmless.

A live `uvicorn` run plus `scripts/health_check.sh` and `scripts/test_api.sh` was also executed: `/health` → 200,
valid `/linkedin` → 200, missing `topic` → 422, `dry_run:"maybe"` → 422.

## Test types

* **Unit** – `test_validation.py` and the gate/escaping tests in `test_guardrails.py` (no HTTP).
* **Integration** – `test_api.py` and the `/publish`, `/notify/slack`, `/log` tests (FastAPI TestClient, external HTTP mocked).
* **Static workflow validation** – `test_workflow_structure.py` (parses the n8n JSON; does *not* run n8n).
* **End-to-end** – `test_e2e_*` in `test_guardrails.py` are a **Python simulation** of the n8n routing against the real API.
  The genuine end-to-end test is the manual n8n run in section “Manual tests” below.

## Test catalogue

Run any one with `python -m pytest tests/<file>.py::<test> -v`.

| Requirement | Test(s) | Type | Expected | Demonstrates |
|---|---|---|---|---|
| Health check | `test_health_ok` | integration | 200, `status: ok`, `publishing_enabled: false` | service up with safe defaults |
| Swagger | `test_swagger_docs_available` | integration | `/docs` 200, `/linkedin` in OpenAPI | interactive docs present |
| Valid request / structure | `test_valid_request_returns_full_structure` | integration | 200, all response keys, 3–5 hashtags | contract honoured |
| Agent hand-offs | `test_agent_trace_shows_handoffs` | integration | ordered trace Ideation→Drafting→Hashtag | multi-agent flow |
| Missing fields | `test_missing_required_field_gives_422[*]` | integration | 422 naming the field | Pydantic validation |
| Invalid types | `test_invalid_types_give_422` | integration | 422 | type safety |
| Empty / too long | `test_empty_and_blank_strings_rejected`, `test_excessively_long_content_rejected` | integration | 422 | length limits |
| Confidence pass/fail | `test_clean_draft_scores_full`, `test_empty_draft_is_blocking`, `test_unsupported_percentage_claim_blocks`, `test_prohibited_phrase_blocks`, `test_e2e_low_confidence_never_publishes` | unit/sim | score 1.0 vs ≤0.40 | scoring + blocking cap |
| Hashtag rules | `test_bad_hashtags_fail[*]` | unit | check fails | format/limits |
| Dry-run routing | `test_e2e_dry_run_routes_to_slack` | sim | route `slack_dry_run` | dry-run safety |
| Missing approval | `test_high_confidence_alone_cannot_publish`, `test_e2e_live_without_approval_waits_in_slack` | integration/sim | blocked / awaiting approval | human gate |
| Publishing disabled | `test_publish_disabled_never_calls_anything` | integration | blocked, **zero network calls** | kill switch |
| Mock publishing | `test_mock_publish_is_clearly_simulated` | integration | `simulated`, `MOCK-…`, no network | safe test mode |
| Real-mode request shape | `test_real_mode_sends_expected_request` | integration (mocked) | POST `/rest/posts`, version + protocol headers | adapter correctness (not a live post) |
| LinkedIn auth error | `test_linkedin_authorization_error_returns_502` | integration (mocked) | 502, token not leaked | error handling |
| Logging | `test_generation_is_logged`, `test_log_endpoint_success_and_redaction` | integration | row stored, secrets redacted | observability |
| Microservice error | `test_microservice_error_is_logged_and_returns_500` | integration | 500 + error row | failure traceability |
| LLM unavailable | `test_llm_failure_falls_back_to_deterministic` | integration | deterministic + warning | fail-safe |
| Slack failure | `test_slack_failure_is_reported_without_leaking_url`, `test_slack_network_error_is_reported` | integration (mocked) | 502, no URL in body | honest failure reporting |
| Slack fallback | `test_slack_without_webhook_uses_local_outbox` | integration | `local_outbox` (not “delivered”) | no fabricated delivery |
| Workflow wiring | `test_connections_reference_existing_nodes`, `test_publishing_only_reachable_through_both_gates`, … | static | pass | structure + safety |
| Expression ↔ schema | `test_response_expressions_match_api_schema`, `test_request_body_fields_match_api_request` | static | pass | expressions match real fields |

## Manual tests you must run (🟡 not executed here)

| # | Objective | Command / action | Expected (example only) |
|---|---|---|---|
| M1 | Node-level test | In n8n open **AutoGen Microservice (/linkedin)** → *Execute step* | 1 item on output 0 with `draft`, `hashtags`, `confidence_score` |
| M2 | n8n HTTP failure | Stop uvicorn, execute the node (or set `api_base_url` to a wrong port) | item leaves the **error** output → *Handle Generation Error* → *Log Error*; nothing is published |
| M3 | 422 handling | Blank the `topic` value in *Topic Context*, run | error output taken, log row with `route=error_blocked` |
| M4 | Dry-run end-to-end | Manual Trigger → *Execute workflow* with defaults | Slack route; Slack message (or `data/slack_outbox.jsonl` line); log row `slack_dry_run` |
| M5 | Low-confidence | Set `confidence_threshold` to `1.0` or add `avoid: payments` | route `review_low_confidence`, Slack review, no publish |
| M6 | Approval blocked | `dry_run=false`, `human_approved=false` | route `slack_awaiting_approval` |
| M7 | Disabled publishing | `dry_run=false`, `human_approved=true`, `ENABLE_LINKEDIN_PUBLISHING=false` | `/publish` returns `blocked` / `publishing_disabled` |
| M8 | Mock publishing | additionally `ENABLE_LINKEDIN_PUBLISHING=true`, `PUBLISH_MODE=mock`, restart API | `publishing_status=simulated`, `MOCK-…` id |
| M9 | Log review | `sqlite3 data/execution_log.db "select timestamp,request_id,route,publishing_status,confidence_score from execution_log order by id desc limit 10;"` | rows for each run |
| M10 | Real Slack | set `SLACK_WEBHOOK_URL`, restart, run M4 | message in your channel and log row delivery path; verify visually |
| M11 | Live LinkedIn | *Optional.* Requires app, `w_member_social`, token, URN, API version | Not tested in the build environment; the adapter is covered only by mocked tests |

Fill in your real results here:

| Test | Date | Result | Evidence file |
|---|---|---|---|
| M1 | | | |
