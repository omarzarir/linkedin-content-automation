# Design decisions and trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| **AutoGen-style, not Microsoft AutoGen** | The brief asks for an “AutoGen-style” service; plain Python runs offline, is deterministic and testable, and avoids a framework/version dependency. | No real LLM-to-LLM conversation loop. The orchestrator is a fixed pipeline; swapping in `autogen-agentchat` later only touches `app/agents.py`. |
| **Deterministic fallback + optional OpenAI-compatible LLM** | Project runs with no paid key; LLM failure never breaks the flow. | Template drafts are plain. The LLM path is covered by a mocked test only; it was not run against a live provider. |
| **Rule-based confidence** | Explainable, reproducible, weighted per check; no pretending it is a probability. | Cannot judge nuance or factual truth; the “unsupported claim” check only compares numbers/claims to the supplied context. |
| **Blocking checks cap the score at 0.40** | One serious failure (prohibited phrase, unsourced number, empty draft) must not be averaged away by other good checks. | Strict – may over-block. Visible in `validation_results`. |
| **Gates enforced in n8n *and* in `/publish`** | Defence in depth: a mis-edited workflow still cannot publish on confidence alone. | Logic lives in two places; `test_workflow_structure.py` and `test_guardrails.py` guard both. |
| **Human approval is a separate input** (`human_approved`, default false) | A high score never implies permission. | The sample workflow has no interactive approval UI. Approval = re-running with `human_approved=true`. A production version could use n8n *Wait* or Slack interactive buttons. |
| **Slack through the API (`/notify/slack`)** | Keeps the webhook secret in `.env`, out of the exported workflow JSON; gives an honest `local_outbox` fallback. | The brief mentions an n8n Slack integration; the HTTP Request node is used instead of the Slack node. You can swap in n8n's Slack node (OAuth credential) without other changes. |
| **Logging via `/log` to SQLite** | Free, local, zero extra infra, central redaction of secrets. | No dashboard; query with `sqlite3`/curl. |
| **Mock publishing mode** | Lets the whole path be demonstrated safely; result is labelled `simulated` with `MOCK-` ids. | Real LinkedIn behaviour is unverified until you test with your own app. |
| **Official LinkedIn Posts API only** | `POST /rest/posts` with `LinkedIn-Version` and `X-Restli-Protocol-Version: 2.0.0`; commentary in “little text” (reserved characters escaped, hashtags as `{hashtag\|\#\|Tag}`). No browser automation. | Requires your own developer app, `w_member_social`, a token and an author URN; version header must be maintained. |
| **Set / IF nodes, no Code node** | Matches the brief; simple to read. | A few expressions use JavaScript inside `{{ }}` (e.g. `join`, ternary); allowed by the brief (“no JavaScript *nodes*”). |
| **Docker network name `linkedin-api`** | Avoids the `localhost`-inside-container pitfall. | Must change `api_base_url` for other topologies. |
| **Binds to 127.0.0.1** | n8n and the API are not exposed to the network. | Remote access needs an SSH tunnel or HTTPS reverse proxy with authentication. |

## Security notes
* No secret is hard-coded; `.env` is git-ignored; `.env.example` has empty values.
* Logs and error bodies redact webhook URLs, bearer tokens and `token=` style values.
* Exposing n8n or the API publicly without TLS and authentication would let anyone trigger runs or read logs: don't.
* The API itself has **no authentication** (course scope). Add an API key/reverse-proxy auth before any non-local use.
* LinkedIn access tokens expire and are personal; never paste them into screenshots.
