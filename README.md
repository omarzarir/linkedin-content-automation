# AI-Powered LinkedIn Content Automation with n8n and an AutoGen-style Microservice

**Student:** Syed Omar Zarir · omar.zarir@gmail.com · **Course:** Multi-Agent Ecosystems
**Case study:** FinEdge Mumbai (fictional fintech). The business figures in the brief (15+ hours/week, 45% engagement drop) are case-study assumptions, not measured results.

A FastAPI microservice with three cooperating agents (Ideation → Drafting → Hashtag) plus a validation stage returns ideas, a draft, hashtags and a documented confidence score. An importable n8n workflow calls it on a schedule, composes the post, applies a confidence/dry-run/human-approval gate, sends drafts to Slack, logs every run to SQLite, and keeps LinkedIn publishing **disabled by default** (with a clearly-labelled mock mode).

> **Honest labelling:** the agent layer is a *lightweight AutoGen-style* implementation in plain Python. It is **not** the Microsoft AutoGen framework.

## Features
* `GET /health`, `POST /linkedin`, Swagger at `/docs`; Pydantic validation (422 on bad input).
* Deterministic mode (no API key needed) + optional OpenAI-compatible LLM with safe fallback.
* 9 weighted validation checks, blocking failures, confidence 0–1 (heuristic, not a probability).
* Approval gate enforced in n8n **and** server-side; high confidence never bypasses human approval.
* Slack incoming-webhook notifications with an honest local-outbox fallback.
* Publishing service separate from generation: `blocked` / `simulated` (mock) / `published` (real LinkedIn Posts API).
* SQLite execution log with secret redaction; `/logs` viewer.
* 76 pytest tests; static validation of the n8n workflow against the API schema.

## Architecture
See [`docs/architecture.md`](docs/architecture.md) for six Mermaid diagrams, the decision table and the score formula.

```
n8n: Schedule/Manual → Brand Config → Topic Context → HTTP /linkedin → Compose Final
      → Confidence Threshold Check → Dry-Run & Approval Gate → (Slack review | /publish) → Build Log Record → /log
      (HTTP error output → Handle Generation Error → /log)
```

## Prerequisites
Ubuntu VM (22.04/24.04), Python 3.10+, `git`, `curl`, `sqlite3`, Docker + Compose (for the recommended n8n setup). Details: [`docs/implementation-guide.md`](docs/implementation-guide.md).

## Quick start
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m pytest -q                          # run the tests
uvicorn main:app --host 127.0.0.1 --port 8000
scripts/health_check.sh && scripts/test_api.sh   # second terminal
```
Open <http://127.0.0.1:8000/docs>.

## Configuration (`.env`)
| Variable | Default | Meaning |
|---|---|---|
| `CONFIDENCE_THRESHOLD` | 0.80 | server-side minimum for publishing |
| `DRY_RUN` | true | default dry-run flag (n8n also carries its own) |
| `ENABLE_LINKEDIN_PUBLISHING` | false | master switch; false = `/publish` never calls anything |
| `PUBLISH_MODE` | mock | `mock` (simulated) or `linkedin` (real) |
| `SLACK_WEBHOOK_URL` | empty | empty = local outbox only |
| `LLM_*` | empty | optional OpenAI-compatible provider |
| `LINKEDIN_ACCESS_TOKEN`, `LINKEDIN_AUTHOR_URN`, `LINKEDIN_API_VERSION` | empty | only for `PUBLISH_MODE=linkedin` |
| `LOG_DB_PATH`, `SLACK_OUTBOX_PATH` | `data/…` | storage locations |

## Starting n8n and importing the workflow
```bash
docker compose up -d --build        # API on 127.0.0.1:8000, n8n on 127.0.0.1:5678
```
In n8n: *Import from file* → `n8n/linkedin_content_workflow.json`; check `api_base_url` in **Brand Config** (`http://linkedin-api:8000` for compose). No credentials are stored in the workflow. Inside Docker, `localhost` is the container itself — see the networking notes in the guide.

## API example
```bash
curl -s -X POST http://127.0.0.1:8000/linkedin -H 'Content-Type: application/json' -d @- <<'JSON'
{"brand_name":"FinEdge Mumbai","industry":"Fintech","brand_voice":"Professional, clear, optimistic and jargon-light",
 "target_audience":"CFOs and finance leaders at Indian SMEs","topic":"Secure digital payments for SMEs",
 "context":"Digital payments are becoming central to how SMEs get paid. Strong authentication and clear audit trails help finance teams reduce operational risk.",
 "objective":"Educate the audience and start a discussion","content_constraints":["avoid: guaranteed returns"],"dry_run":true}
JSON
```
JSON Schema: [`docs/api-schema.json`](docs/api-schema.json).

## Testing
`python -m pytest -v` — see [`docs/testing-report.md`](docs/testing-report.md) for what was executed vs. what you must verify on your own VM (n8n execution, real Slack, live LinkedIn).

## Slack setup / LinkedIn requirements
Step-by-step in the implementation guide (sections 11–12). Short version: put the Slack webhook only in `.env`; for LinkedIn you need your own developer app, the *Share on LinkedIn* product (`w_member_social`), an OAuth token, your author URN and a supported `LinkedIn-Version`. Live posting is untested in this repository.

## Security notes
No secrets in code or workflow; `.env` and databases are git-ignored; logs redact webhook URLs/tokens; services bind to `127.0.0.1`; the API has no authentication — do not expose it or n8n publicly without TLS and auth.

## Screenshots
Follow [`evidence/screenshot-checklist.md`](evidence/screenshot-checklist.md) and capture your own; sample output in the docs is **not** evidence.

## Troubleshooting
[`docs/troubleshooting.md`](docs/troubleshooting.md).

## Limitations
* n8n import/execution, Docker containers, real Slack delivery and live LinkedIn posting were **not** executed in the build environment.
* Template-based drafts; the confidence score is a heuristic; no interactive approval UI.
* Workflow targets recent n8n 1.x node versions (Set 3.4, IF 2.2, HTTP Request 4.2, Schedule Trigger 1.2); re-add a node if your instance complains.

## License considerations
No license file is included. Choose one before publishing (e.g. MIT). Respect LinkedIn's API terms and Slack's terms; n8n uses a fair-code license (Sustainable Use License) — check it for your use.

## Repository map
`main.py` · `app/` (config, schemas, agents, guardrails, db, notify, publisher, llm) · `n8n/` · `tests/` · `scripts/` (incl. `build_workflow.py` that regenerates the workflow JSON) · `docs/` · `evidence/`
