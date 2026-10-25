# Screenshot checklist

Capture **your own** real screens. Hide tokens, webhook URLs, emails you don't want public and API keys. Save PNGs in `evidence/`
(they are git-ignored by default; remove that rule if you want them in the repo).

| # | Purpose | Steps to reach it | Must be visible | Filename | Report section | Caption |
|---|---|---|---|---|---|---|
| 1 | Ubuntu environment | `lsb_release -a; nproc; free -h; pwd; ls` in project dir | Ubuntu version, resources, project files | `01-ubuntu-env.png` | 17 | Ubuntu VM and project directory |
| 2 | venv + dependencies | `source .venv/bin/activate && pip install -r requirements.txt && pip list \| grep -Ei "fastapi\|uvicorn\|pydantic"` | `(.venv)` prompt, installed packages | `02-venv-deps.png` | 17 | Python virtual environment with dependencies |
| 3 | API running | `uvicorn main:app --host 127.0.0.1 --port 8000` | “Application startup complete” | `03-uvicorn.png` | 16 | FastAPI service running under Uvicorn |
| 4 | Swagger UI | browse `/docs`, expand `POST /linkedin` | endpoints list | `04-swagger.png` | 14 | Interactive API documentation |
| 5 | Health | `scripts/health_check.sh` or browser `/health` | `status: ok`, safe defaults | `05-health.png` | 16 | Health endpoint response |
| 6 | curl request | the curl command from the guide | command + HTTP 200 | `06-curl-request.png` | 19 | Successful /linkedin request via curl |
| 7 | JSON output | pipe through `python3 -m json.tool` | ideas, draft, confidence_score, hashtags | `07-json-output.png` | 14 | Structured response from the multi-agent service |
| 8 | Source code | open `app/agents.py` and `app/guardrails.py` in editor | agent classes, weights | `08-source.png` | 13 | Agent orchestration and guardrail code |
| 9 | n8n dashboard | `http://127.0.0.1:5678` | workflow list | `09-n8n-dashboard.png` | 15 | n8n dashboard |
| 10 | Imported workflow | open workflow, *Fit view* | all nodes + connections | `10-workflow-canvas.png` | 15 | Imported workflow canvas |
| 11 | Node execution | execute **AutoGen Microservice** node | output panel with draft/hashtags | `11-node-exec.png` | 19 | Individual node execution |
| 12 | Slack notification | real webhook run, open Slack channel (or `tail data/slack_outbox.jsonl` for the local path — label it “local outbox”) | draft, hashtags, confidence, request ID, “human review required” | `12-slack.png` | 19 | Slack dry-run review message |
| 13 | Approval gate | run workflow; screenshot the IF nodes with highlighted branches (also one low-confidence or `human_approved=false` run) | which branch executed | `13-approval-gate.png` | 15 | Approval gate routing |
| 14 | Log records | `sqlite3 data/execution_log.db "select timestamp,request_id,route,confidence_score,publishing_status from execution_log order by id desc limit 10;"` | rows incl. an error or blocked case | `14-db-log.png` | 19 | Execution log in SQLite |
| 15 | Tests | `python -m pytest -v` | pass summary | `15-pytest.png` | 19 | Automated test results |
| 16 | End-to-end | full-workflow execution view | green nodes, final log node | `16-e2e.png` | 19 | End-to-end workflow execution |
| 17 | Repo structure | `tree -a -I '.venv\|.git\|__pycache__'` | all deliverables | `17-repo-tree.png` | 16/29 | Final repository structure |

Optional extras: failure demo (stop API → error branch), mock publish response (`simulated`, `MOCK-…`), rendered Mermaid diagrams from `docs/architecture.md`.
