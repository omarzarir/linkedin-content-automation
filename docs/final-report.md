# AI-Powered LinkedIn Content Automation with n8n and an AutoGen-style Microservice

## 1. Title page
**Project:** AI-Powered LinkedIn Content Automation with n8n and AutoGen Microservice
**Course-End Project – Multi-Agent Ecosystems**
**Student:** Syed Omar Zarir · **Email:** omar.zarir@gmail.com
**Date:** ____ (insert submission date)

## 2. Student and course details
| Field | Value |
|---|---|
| Name | Syed Omar Zarir |
| Email | omar.zarir@gmail.com |
| Course | Multi-Agent Ecosystems |
| Case study | FinEdge Mumbai (fictional fintech, 500+ employees) |
| Repository | ____ (insert GitHub URL) |

## 3. Abstract
This project implements an automated, human-supervised LinkedIn content pipeline for a fictional fintech. A FastAPI microservice orchestrates three role-specialised agents (Ideation, Drafting, Hashtag) and a rule-based validation stage that yields a documented confidence score. An n8n workflow schedules runs, supplies brand and topic configuration, calls the service, composes the final post, and routes it through a confidence, dry-run and human-approval gate to Slack or to a publishing service that is disabled by default. Every run is logged to SQLite. The agent layer is an AutoGen-*style* design in plain Python, not Microsoft AutoGen. Automated tests (76) pass in the build environment; n8n execution, real Slack delivery and live LinkedIn posting must be verified on the student's VM. No business-outcome measurements were taken; benefits are expectations only.

## 4. Introduction
Content-led marketing on LinkedIn needs consistency, speed and brand voice. Large language models and agent frameworks make drafting cheap, but publishing under a company's name needs controls. This project demonstrates multi-agent orchestration, workflow automation, structured API communication, guardrails, approval routing, logging and error handling in one reproducible system.

## 5. Problem statement
Per the project brief (case-study assumptions, not verified metrics): the content team spends 15+ hours per week drafting posts; inconsistent posting is said to have reduced engagement by 45%; manual production misses trending topics; executive posts lack a unified voice.

## 6. Project objectives
1. Build a multi-agent microservice returning ideas, a draft, hashtags and a confidence score as validated JSON.
2. Build an n8n workflow with schedule, brand config, microservice call, compose, approval gate, Slack and publishing routes.
3. Guarantee that nothing is published without explicit enablement and human approval.
4. Log runs and errors for traceability; test each component and the flow.
5. Document design decisions, limitations and evidence honestly.

## 7. Scope and assumptions
In scope: local/VM deployment, deterministic generation, optional LLM, Slack webhook, mock and (optional) real LinkedIn publishing adapter, SQLite logging. Out of scope: production hosting, authentication for the API, analytics of post performance, interactive approval UI. Assumptions: Ubuntu VM, Docker available, user-owned Slack workspace and LinkedIn app if live integrations are wanted, case-study figures are illustrative.

## 8. Existing process and proposed solution
*Existing (per brief):* manual drafting, irregular posting, ad-hoc review. *Proposed:* scheduled generation of ideas/draft/hashtags, automated quality gates, Slack review by a human, controlled publishing, complete audit log. *Expected benefits (unmeasured):* reduced drafting effort, more consistent cadence and voice. Evidence placeholder: ____ (insert measured drafting time before/after, if collected).

## 9. Functional requirements
FR1 `/health`; FR2 `/linkedin` accepting brand+topic context; FR3 three agents with hand-offs; FR4 validation and 0–1 confidence; FR5 hashtags 3–5; FR6 n8n schedule + manual trigger; FR7 compose final post; FR8 threshold + dry-run + approval gate; FR9 Slack review; FR10 publishing adapter (mock/real) behind gates; FR11 execution logging; FR12 error path that never publishes.

## 10. Non-functional requirements
Safety (publishing off by default, double enforcement); reproducibility (deterministic mode, pinned test environment); security (no hard-coded secrets, redaction, loopback binding); maintainability (modular `app/` package, tests); observability (SQLite log, agent trace); portability (venv or Docker).

## 11. Technology stack and justification
| Technology | Why |
|---|---|
| Ubuntu VM, Python 3, venv | course environment; isolation |
| FastAPI + Uvicorn + Pydantic | typed contracts, automatic validation and Swagger |
| n8n (Schedule, Set, IF, HTTP Request) | visual orchestration required by the brief; no Code node |
| SQLite | free, zero-admin logging |
| Slack incoming webhook | simple, documented, secret kept in `.env` |
| httpx | HTTP client for Slack/LinkedIn/LLM; mockable in tests |
| pytest + TestClient | fast unit/integration tests |
| Docker Compose | consistent networking for n8n + API |
| Mermaid | diagrams as code |

## 12. System architecture
See `docs/architecture.md` diagrams 1 and 6 (insert rendered images here). Components: n8n workflow; FastAPI service (`/linkedin`, `/log`, `/logs`, `/notify/slack`, `/publish`, `/health`); SQLite; optional Slack, LLM and LinkedIn endpoints.

## 13. Multi-agent design
| Agent | Input | Output | Responsibility |
|---|---|---|---|
| IdeationAgent | request | 4 `Idea`s | propose distinct angles (templates or LLM) |
| (selection) | ideas + objective | selected idea | match angle to objective |
| DraftingAgent | request + selected idea | draft text | write post using only supplied context |
| HashtagAgent | request + idea + draft | 3–5 hashtags | valid, unique, CamelCase tags |
| Validation | ideas, draft, hashtags | 9 checks + score | gatekeeping and confidence |
The orchestrator (`AgentGroup`) records an `agent_trace` of six hand-offs. Label: AutoGen-*style*; not Microsoft AutoGen. Diagram: architecture.md #2.

## 14. API design and data schemas
Request fields: `brand_name`, `industry`, `brand_voice`, `target_audience`, `topic`, `context`, `objective`, `content_constraints[]`, `dry_run` (length limits and `extra=forbid` in `app/schemas.py`). Response: `request_id`, `status`, `mode`, `generated_at`, `ideas[]`, `selected_idea`, `draft`, `confidence_score`, `confidence_explanation`, `hashtags[]`, `validation_results{passed,checks[],blocking_failures[]}`, `warnings[]`, `agent_trace[]`. Full JSON Schema: `docs/api-schema.json`. Errors: 422 (validation), 500 (generation failure, logged), 502 (Slack/LinkedIn failure).

**Confidence score:** `round(Σ weight×score, 2)`; blocking failure ⇒ capped at 0.40; weights in architecture.md; heuristic, not calibrated.

## 15. Workflow design
16 nodes: Schedule Trigger (Tue/Thu 09:00, imported inactive), Manual Trigger, Brand Config, Topic Context, AutoGen Microservice (/linkedin) (timeout 60 s, 2 tries, error output), Compose Final, Confidence Threshold Check, Dry-Run & Approval Gate, Route nodes, Slack Notification, LinkedIn Publishing (disabled by default), Build Log Record, Log Execution, Handle Generation Error, Log Error. Insert canvas screenshot (#10) and decision table (architecture.md).

## 16. Implementation steps
Environment → venv/dependencies → `.env` → tests → uvicorn → curl → Docker Compose → import workflow → node tests → full run → Slack → (optional) LinkedIn → export → evidence. Details: `docs/implementation-guide.md`.

## 17. Environment configuration
Variables in README table; safe defaults; networking: `http://linkedin-api:8000` inside Docker, `host.docker.internal` for host API, `127.0.0.1` when both on host; services bound to loopback. Insert screenshots #1–#3.

## 18. Testing methodology
Unit (validation, gates, escaping), integration (TestClient with mocked external HTTP), static workflow validation (connections, expression ↔ schema), simulated end-to-end (Python replica of the routing), and manual n8n tests M1–M11 (testing-report.md).

## 19. Test cases and results
**Executed by the assistant that built the repo (not by the student):** `pytest` → 76 passed, 1 harmless warning; live uvicorn + curl: health 200, valid 200, missing field 422, wrong type 422.
**To be executed by the student:** manual tests M1–M11.
Student results table: ____ (copy from testing-report.md and fill in with your own dates/results).

## 20. Screenshot evidence
Insert the 17 screenshots listed in `evidence/screenshot-checklist.md` with captions. Placeholder: ____. Do not include tokens/webhooks.

## 21. Error handling and troubleshooting
HTTP failures leave the microservice node through its error output → *Handle Generation Error* → logged, never published. Slack failures return 502 and are logged. Publishing failures return 502 without leaking tokens. LLM failures fall back to deterministic mode with a warning. See `docs/troubleshooting.md`.

## 22. Security and privacy considerations
No hard-coded secrets; `.env` ignored by git; redaction of webhook/token patterns in logs; loopback-only ports; API has no authentication (not for public exposure); LinkedIn tokens are personal and expire; logs store drafts and topics only, no personal data; browser automation is never used for LinkedIn.

## 23. Design decisions and trade-offs
Summarised from `docs/design-decisions.md`: AutoGen-style vs framework; deterministic fallback; rule-based confidence; double-enforced gates; Slack via API; SQLite logging; mock publishing.

## 24. Limitations
n8n import/execution, Docker runtime, Slack delivery and LinkedIn posting not verified in the build environment; node versions may need re-adding on other n8n releases; template drafts; heuristic confidence; fact-checking limited to numbers/claims versus supplied context; no interactive approval; no authentication on the API; no measured business outcomes.

## 25. Future enhancements
Real Microsoft AutoGen agents; LLM-based critic; n8n *Wait* node or Slack buttons for approval; API key auth; dashboards over the SQLite log; image/document posts; analytics ingestion to tune the threshold; multi-brand configuration.

## 26. Conclusion
The repository delivers a complete, safety-first reference implementation of an agent-driven content workflow with traceable decisions. Its value as evidence depends on the student running and capturing the live n8n, Slack and (optional) LinkedIn steps.

## 27. Student reflection
See `docs/project-reflection.md`; replace the draft with your own experience.

## 28. References
* LinkedIn Marketing / Community Management – Posts API and little text format (Microsoft Learn). 
* LinkedIn – Share on LinkedIn product and OAuth 2.0 authorization code flow documentation.
* n8n documentation – self-hosting with Docker, Set/IF/HTTP Request/Schedule Trigger nodes (docs.n8n.io).
* Slack – Incoming Webhooks (api.slack.com).
* FastAPI, Pydantic, Uvicorn, pytest documentation.
* Course-end project problem statement (provided brief).
(Add access dates.)

## 29. Appendix – key commands and configuration
```bash
source .venv/bin/activate && python -m pytest -v
uvicorn main:app --host 127.0.0.1 --port 8000
docker compose up -d --build
curl -s "http://127.0.0.1:8000/logs?limit=5"
sqlite3 data/execution_log.db "select * from execution_log order by id desc limit 5;"
python scripts/build_workflow.py        # regenerate n8n workflow JSON
```
`.env` safe defaults: `CONFIDENCE_THRESHOLD=0.80`, `DRY_RUN=true`, `ENABLE_LINKEDIN_PUBLISHING=false`, `PUBLISH_MODE=mock`.
