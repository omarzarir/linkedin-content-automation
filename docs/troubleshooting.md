# Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `pip install` conflicts or `externally-managed-environment` | installing into system Python | `python3 -m venv .venv && source .venv/bin/activate`, then `pip install -r requirements.txt` |
| `python3 -m venv` fails | missing package | `sudo apt install python3-venv python3-pip` |
| `Address already in use` on 8000 | another process | `ss -ltnp \| grep 8000`; stop it or run uvicorn with `--port 8001` and update `api_base_url` |
| `ModuleNotFoundError: app` | running from wrong directory | run uvicorn/pytest from the repository root |
| HTTP **422** from `/linkedin` | request body fails validation | read `detail[].loc` and `msg`; typical: missing field, `dry_run` not boolean, `content_constraints` not an array, text over the length limit, unknown extra field (`extra=forbid`) |
| HTTP **500** from `/linkedin` | exception in agents | response contains `request_id`; `curl ".../logs?request_id=<id>"` shows `error_details` |
| `Connection refused` from n8n | wrong host in `api_base_url`; `localhost` inside Docker is the n8n container | use `http://linkedin-api:8000` (compose), `http://host.docker.internal:8000` (n8n in Docker, API on host; Linux needs `extra_hosts: host.docker.internal:host-gateway` and uvicorn on `--host 0.0.0.0`), or `http://127.0.0.1:8000` (both on host) |
| `curl: (7)` from host to API in Docker | port bound to loopback only | use `127.0.0.1:8000`, not the VM IP (by design) |
| n8n shows `[undefined]` / expression error | wrong node name or field path | click the field → *Expression* preview; node names must match exactly (`$('Topic Context')`); response fields are listed in `docs/api-schema.json` |
| Compose: `env file .env not found` | `.env` missing | `cp .env.example .env` |
| Compose: `.env` changes ignored | container not recreated | `docker compose up -d --force-recreate linkedin-api` |
| n8n login loop / “secure cookie” warning on plain HTTP | `N8N_SECURE_COOKIE` | local-only: `N8N_SECURE_COOKIE=false` (already in compose); use HTTPS for anything remote |
| Imported workflow shows no credentials needed | by design | this workflow stores **no** credentials in n8n; secrets live in the API's `.env` |
| Slack `delivery: local_outbox` | `SLACK_WEBHOOK_URL` empty | create webhook, set it in `.env`, restart API. This is the honest fallback, not a Slack success |
| Slack 502 `Slack returned HTTP 404` / `no_service` | revoked/typo'd webhook | recreate the webhook |
| Slack 502 `HTTP 403`/`invalid_token` | wrong URL | webhook must look like `https://hooks.slack.com/services/...` |
| `/publish` → `blocked` | a gate failed | read `blocked_reasons` (e.g. `publishing_disabled`, `human_approval_missing`, `dry_run_enabled`) |
| `/publish` → 502 with `HTTP 401` | expired/invalid LinkedIn token | tokens expire (commonly ~60 days for the member flow); re-authorise |
| 502 with `HTTP 403` | token lacks permission / product not added | add the *Share on LinkedIn* product (grants `w_member_social`) and re-authorise; posting as an organisation needs organisation permissions and a page role |
| 502 with `HTTP 400/422/426` | bad payload or API version | check `LINKEDIN_API_VERSION` (format `YYYYMM`, must be a currently supported version); post body is escaped “little text” |
| Post truncated on LinkedIn | unescaped reserved characters | handled by `to_little_text`; keep that function in the path |
| Missing env variables | `.env` not loaded | start uvicorn from repo root; `GET /health` shows the effective threshold/mode (never secrets) |

## Using the log to debug

```bash
curl -s "http://127.0.0.1:8000/logs?limit=10" | python3 -m json.tool
sqlite3 data/execution_log.db "select route, count(*) from execution_log where stage='workflow' group by route;"
sqlite3 data/execution_log.db "select round(avg(confidence_score),2), min(confidence_score) from execution_log where stage='generate';"
```
Use the route distribution and score spread to tune `CONFIDENCE_THRESHOLD`: if most posts fall below it, inspect which
check fails (`validation_results.checks[*].detail`) before lowering the threshold.
