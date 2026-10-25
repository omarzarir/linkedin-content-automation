# Implementation guide (Ubuntu VM)

Run every command on the **Ubuntu VM** in a terminal unless stated otherwise. Outputs shown are **examples**, not results
from your machine. The repository already contains all files; steps 5–6 tell you how to get it onto the VM.

## 1. Check the system
```bash
lsb_release -a          # e.g. Ubuntu 22.04 / 24.04
nproc && free -h && df -h /     # n8n + API are light: ~2 vCPU, 2-4 GB RAM, 5 GB disk is comfortable
```

## 2. Install prerequisites
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git curl sqlite3
python3 --version       # 3.10+ works; 3.12 used in the Dockerfile
```
Docker (recommended for n8n): follow <https://docs.docker.com/engine/install/ubuntu/>, or for a quick start:
```bash
sudo apt install -y docker.io docker-compose-v2
sudo usermod -aG docker "$USER" && newgrp docker
docker --version && docker compose version
```
(Alternative to Docker: Node.js + `npm install -g n8n` then `n8n start`; see <https://docs.n8n.io/hosting/>. Check the Node version range n8n currently supports first.)

## 3. Get the project
```bash
mkdir -p ~/projects && cd ~/projects
# from GitHub (after you push it) or copy the zip you were given:
git clone <your-repo-url> linkedin-content-automation   # or: unzip linkedin-content-automation.zip
cd linkedin-content-automation
```

## 4. Python virtual environment and dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```
Creates `.venv/` (ignored by git). Example tail: `Successfully installed fastapi-… uvicorn-… pydantic-… httpx-…`.

## 5. Configuration
```bash
cp .env.example .env
nano .env     # defaults are safe: DRY_RUN=true, ENABLE_LINKEDIN_PUBLISHING=false, PUBLISH_MODE=mock
```
Leave `SLACK_WEBHOOK_URL`, LLM and LinkedIn values empty for the first run.

## 6. Run the tests first
```bash
python -m pytest -v
```
Expected: all tests pass (the author's run: 76 passed). Screenshot this (evidence #15).

## 7. Start the API (host mode)
```bash
uvicorn main:app --host 127.0.0.1 --port 8000
```
Example: `Uvicorn running on http://127.0.0.1:8000`. Second terminal:
```bash
scripts/health_check.sh            # expect {"status":"ok",...} then OK
scripts/test_api.sh                # valid -> 200, missing field -> 422, wrong type -> 422
```
Open `http://127.0.0.1:8000/docs` (Swagger). On a headless VM tunnel it: `ssh -L 8000:127.0.0.1:8000 user@vm`.

Manual curl:
```bash
curl -s -X POST http://127.0.0.1:8000/linkedin -H 'Content-Type: application/json' -d '{
 "brand_name":"FinEdge Mumbai","industry":"Fintech",
 "brand_voice":"Professional, clear, optimistic and jargon-light",
 "target_audience":"CFOs and finance leaders at Indian SMEs",
 "topic":"Secure digital payments for SMEs",
 "context":"Digital payments are becoming central to how SMEs get paid. Strong authentication and clear audit trails help finance teams reduce operational risk.",
 "objective":"Educate the audience and start a discussion",
 "content_constraints":["avoid: guaranteed returns"],"dry_run":true}' | python3 -m json.tool
```

## 8. Start n8n and connect it to the API

### Option A – everything in Docker (recommended)
Stop the host uvicorn first (Ctrl-C) so port 8000 is free.
```bash
docker compose up -d --build
docker compose ps
scripts/health_check.sh            # host -> published port 127.0.0.1:8000
docker compose exec n8n wget -qO- http://linkedin-api:8000/health    # container -> container (proves service-name routing)
```
Open n8n at `http://127.0.0.1:5678` (SSH-tunnel `-L 5678:127.0.0.1:5678` if remote) and create the owner account.
In the workflow, `api_base_url` stays `http://linkedin-api:8000`.

### Option B – API on host (uvicorn), n8n in Docker
Run uvicorn with `--host 0.0.0.0`, add to the `n8n` service in `docker-compose.yml`:
`extra_hosts: ["host.docker.internal:host-gateway"]`, remove the `linkedin-api` service, and set
`api_base_url` to `http://host.docker.internal:8000`. (`localhost` would point at the n8n container – wrong.)

### Option C – n8n installed with npm on the host
`api_base_url` = `http://127.0.0.1:8000`.

## 9. Import and configure the workflow
1. n8n → **Workflows** → ⋯ / **Import from file** → `n8n/linkedin_content_workflow.json`.
2. **No credentials are required** for the sample flow (secrets live in the API's `.env`). Nothing exported from another machine is assumed to work; if you later replace the HTTP nodes with n8n's Slack node, create that credential in *Credentials* in the n8n UI.
3. Open **Brand Config**: check `api_base_url`, brand fields, `confidence_threshold` (0.8), `dry_run` (true), `human_approved` (false). Open **Topic Context** to change topic/context/objective/constraints.
4. The **Schedule Trigger (Tue/Thu 09:00)** is imported *inactive*. n8n schedule times use the workflow/instance timezone (`GENERIC_TIMEZONE`). Activate only when you want scheduled runs.
5. If any node shows a version warning, your n8n is older/newer than the one targeted; re-add that node from the palette and copy the parameters (see limitations).

## 10. Test node by node, then end-to-end
1. Click **Brand Config** → *Execute step*; then **Topic Context**.
2. **AutoGen Microservice (/linkedin)** → *Execute step*: output 0 should show `draft`, `hashtags`, `confidence_score` (screenshot #11).
3. **Compose Final** → *Execute step*: check `final_post`, `validation_passed`.
4. **Confidence Threshold Check** and **Dry-Run & Approval Gate**: true/false branches light up.
5. **Manual Trigger** → *Execute workflow* (screenshots #13, #16).
6. Verify Slack/outbox and log:
```bash
tail -n 1 data/slack_outbox.jsonl          # when no webhook configured
curl -s "http://127.0.0.1:8000/logs?limit=5" | python3 -m json.tool
sqlite3 data/execution_log.db "select timestamp,request_id,route,publishing_status from execution_log order by id desc limit 5;"
```
Failure tests: see `docs/testing-report.md` M2-M8.

## 11. Slack incoming webhook (optional, real delivery)
1. In your own Slack workspace: <https://api.slack.com/apps> → *Create New App* → *Incoming Webhooks* → activate → *Add New Webhook to Workspace* → pick a test channel.
2. Copy the URL **into `.env` only** (`SLACK_WEBHOOK_URL=`). Never paste it into screenshots, n8n nodes, chats or git.
3. `docker compose up -d --force-recreate linkedin-api` (or restart uvicorn); `/health` shows `"slack_configured": true`.
4. Run the workflow. A real delivery is proven by (a) the message appearing in the channel and (b) `/notify/slack` returning `"delivery":"delivered"`. `local_outbox` means nothing was sent to Slack.

Message layout (example): header “DRAFT – human review required”, brand, topic, confidence + validation status, request ID, draft in a code block, hashtags, and “This content has NOT been published to LinkedIn.”

## 12. LinkedIn publishing (optional, off by default)
Requirements (verify against LinkedIn’s current docs: Posts API and little text format):
* A LinkedIn developer app, with the **Share on LinkedIn** product for posting as yourself (`w_member_social`) and Sign In with LinkedIn using OpenID Connect to obtain your member id (`sub`). Posting as an organisation needs organisation permissions and a page role. Permissions vary by account/app approval.
* OAuth 2.0 authorization-code flow to get an access token (expires; re-authorise).
* `.env`: `PUBLISH_MODE=linkedin`, `LINKEDIN_ACCESS_TOKEN`, `LINKEDIN_AUTHOR_URN=urn:li:person:<sub>`, `LINKEDIN_API_VERSION=YYYYMM` (a currently supported version), `ENABLE_LINKEDIN_PUBLISHING=true`.
* In n8n set `dry_run=false`, `human_approved=true` **only after** you reviewed the draft in Slack.
* Endpoint used: `POST https://api.linkedin.com/rest/posts` with headers `Authorization`, `LinkedIn-Version`, `X-Restli-Protocol-Version: 2.0.0`; success is HTTP 201 and the post URN in `x-restli-id`.

Start with `PUBLISH_MODE=mock` and `ENABLE_LINKEDIN_PUBLISHING=true` to rehearse. Live posting was **not** tested by the author of this repo.

## 13. Export and collect evidence
n8n: open the workflow → ⋯ → **Download** → save as `n8n/linkedin_content_workflow_exported.json`. Check it contains no secrets
(`grep -iE "hooks.slack|bearer|token" n8n/*.json`). Then follow `evidence/screenshot-checklist.md`.

## 14. Git
```bash
git init && git add . && git status    # confirm .env, data/*.db, .venv are NOT listed
git commit -m "FinEdge LinkedIn automation: FastAPI agents + n8n workflow"
git branch -M main
git remote add origin <your-empty-repo-url> && git push -u origin main
```
