# Architecture

> Mermaid diagrams below were written to match the implementation. They were **not** rendered by a Mermaid
> engine in the build environment; paste each block into <https://mermaid.live> (or GitHub's preview) to render
> and screenshot them. Only components that exist in the code are drawn.

**Honest labelling:** the multi-agent layer is a *lightweight AutoGen-style* design written in plain Python
(`app/agents.py`). It is **not** the Microsoft AutoGen framework. It reproduces the relevant ideas (role-specialised
agents, explicit message hand-offs, an orchestrator that runs them in order) so it works offline without an API key.

## 1. High-level system architecture
*Report section 12 – System architecture.*

```mermaid
flowchart LR
    subgraph N8N[n8n workflow]
        T[Schedule Trigger / Manual Trigger] --> BC[Brand Config]
        BC --> TC[Topic Context]
        TC --> HTTP[HTTP Request: /linkedin]
        HTTP --> CF[Compose Final]
        CF --> CT{Confidence Threshold Check}
        CT -->|pass| AG{Dry-Run and Approval Gate}
        CT -->|fail| RL[Route: Low Confidence Review]
        AG -->|dry_run=false AND approved| PUB[HTTP Request: /publish]
        AG -->|otherwise| RS[Route: Slack Review]
        RL --> SL[HTTP Request: /notify/slack]
        RS --> SL
        SL --> BL[Build Log Record]
        PUB --> BL
        BL --> LG[HTTP Request: /log]
        HTTP -. error output .-> HE[Handle Generation Error] --> LE[HTTP Request: /log]
    end
    subgraph API[FastAPI microservice]
        L[/linkedin/] --> ORCH[AgentGroup orchestrator]
        ORCH --> IA[IdeationAgent] --> DA[DraftingAgent] --> HA[HashtagAgent]
        HA --> VAL[Validation + confidence score]
        P[/publish/] --> GATES[Publish gates]
        GATES --> MOCK[Mock publisher]
        GATES --> LI[LinkedIn Posts API adapter]
        NS[/notify/slack/]
        LOGEP[/log and /logs/]
    end
    HTTP --> L
    PUB --> P
    SL --> NS
    LG --> LOGEP
    NS --> SLACK[(Slack incoming webhook or local outbox)]
    LI --> LINKEDIN[(LinkedIn - only if enabled and approved)]
    LOGEP --> DB[(SQLite execution_log)]
    L --> DB
    ORCH -. optional .-> LLM[(OpenAI-compatible LLM)]
```

## 2. Agent orchestration sequence
*Report section 13 – Multi-agent design.*

```mermaid
sequenceDiagram
    participant N as n8n
    participant O as AgentGroup
    participant I as IdeationAgent
    participant D as DraftingAgent
    participant H as HashtagAgent
    participant V as Validation
    N->>O: LinkedInRequest (brand, topic, context, objective)
    O->>I: brief
    I-->>O: 4 ideas
    O->>O: select_idea(ideas, objective)
    O->>D: request + selected idea
    D-->>O: draft text
    O->>H: request + selected idea + draft
    H-->>O: 3-5 hashtags
    O->>V: ideas, selected, draft, hashtags
    V-->>O: 9 checks + confidence score
    O-->>N: LinkedInResponse (incl. agent_trace)
```

## 3. n8n workflow
*Report section 15 – Workflow design.* See diagram 1 (left box) – node names are identical to the importable JSON.

## 4. Approval and publishing decision tree
*Report section 7/15 – Guardrails.*

```mermaid
flowchart TD
    A[API result received] --> B{HTTP / API error?}
    B -->|yes| X[Handle Generation Error -> log -> STOP, no publish]
    B -->|no| C{validation_passed AND confidence >= threshold?}
    C -->|no| D[Route low confidence -> Slack review -> log]
    C -->|yes| E{dry_run = false AND human_approved = true?}
    E -->|no| F[Slack review dry-run / awaiting approval -> log]
    E -->|yes| G[POST /publish]
    G --> H{Server gates: ENABLE_LINKEDIN_PUBLISHING, threshold, validation, approval, dry_run, credentials}
    H -->|any fails| I[blocked + reasons -> log]
    H -->|all pass, PUBLISH_MODE=mock| J[simulated post -> log]
    H -->|all pass, PUBLISH_MODE=linkedin| K[POST api.linkedin.com/rest/posts -> log]
```

### Decision table

| Confidence ≥ threshold & valid | `dry_run` | `human_approved` | `ENABLE_LINKEDIN_PUBLISHING` | Result |
|---|---|---|---|---|
| no | any | any | any | Slack review (low confidence), **no publish** |
| yes | true | any | any | Slack dry-run review, **no publish** |
| yes | false | false | any | Slack "awaiting approval", **no publish** |
| yes | false | true | false | `/publish` called, server returns **blocked** (`publishing_disabled`) |
| yes | false | true | true, mode `mock` | **Simulated** publish (`MOCK-…` id) |
| yes | false | true | true, mode `linkedin`, credentials set | **Real** LinkedIn post |
| any | any | any | any, API/validation error | error logged, **no publish** |

The gates are enforced twice: in n8n (IF nodes) and again server-side in `app/publisher.py::evaluate_gates`, so a
mis-edited workflow still cannot publish on confidence alone.

## 5. API request–response sequence
*Report section 14 – API design.*

```mermaid
sequenceDiagram
    participant C as Client (n8n / curl)
    participant F as FastAPI
    participant P as Pydantic
    participant G as AgentGroup
    participant R as guardrails
    participant D as SQLite
    C->>F: POST /linkedin (JSON)
    F->>P: validate LinkedInRequest
    alt invalid
        P-->>C: 422 with field-level errors
    else valid
        F->>G: run(request)
        G-->>F: ideas, draft, hashtags, trace
        F->>R: validate + compute_confidence
        R-->>F: results, score, explanation
        F->>D: insert execution_log (stage=generate)
        F-->>C: 200 LinkedInResponse
    end
```

## 6. Deployment architecture
*Report section 17 – Environment configuration.*

```mermaid
flowchart TB
    subgraph VM[Ubuntu VM]
        subgraph DC[Docker network default]
            N8NC[n8n container :5678]
            APIC[linkedin-api container :8000]
            N8NC -- http://linkedin-api:8000 --> APIC
        end
        VOL1[(n8n_data volume)]
        VOL2[(./data -> execution_log.db, slack_outbox.jsonl)]
        N8NC --- VOL1
        APIC --- VOL2
        BR[Browser on the VM or via SSH tunnel]
    end
    BR -- 127.0.0.1:5678 --> N8NC
    BR -- 127.0.0.1:8000/docs --> APIC
    APIC -- HTTPS optional --> SLACK[(Slack)]
    APIC -- HTTPS optional --> LINKEDIN[(LinkedIn)]
```

**Networking rule:** inside a container, `localhost` is that container. n8n reaches the API at
`http://linkedin-api:8000` (compose service name). If n8n runs in Docker but the API runs on the host with uvicorn,
use `http://host.docker.internal:8000` (add `extra_hosts: ["host.docker.internal:host-gateway"]` to the n8n service on
Linux) and start uvicorn with `--host 0.0.0.0`; if both run directly on the host, use `http://127.0.0.1:8000`.
Change this one value in the **Brand Config** node (`api_base_url`).

## Data passed between components

| From → To | Payload |
|---|---|
| Brand Config → Topic Context | `api_base_url, brand_name, industry, brand_voice, target_audience, confidence_threshold, dry_run, human_approved` |
| Topic Context → `/linkedin` | the 9 `LinkedInRequest` fields (see `docs/api-schema.json`) |
| `/linkedin` → Compose Final | `LinkedInResponse` (request_id, status, ideas, selected_idea, draft, confidence_score, hashtags, validation_results, warnings, agent_trace) |
| Compose Final → gates | `request_id, brand_name, topic, draft, hashtags, final_post, confidence_score, validation_status, validation_passed, confidence_threshold, dry_run, human_approved` |
| Gates → Slack/Publish | route label + the same fields |
| Slack/Publish → Build Log Record → `/log` | one `LogRecord` row |

## Confidence score

`confidence = round(Σ weight × check_score, 2)`; any blocking failure caps it at 0.40.

| Check | Weight | Passes when | Blocking at 0 |
|---|---|---|---|
| required_fields | 0.15 | draft, ≥2 ideas, selected idea, hashtags exist | yes |
| length | 0.10 | 400–1800 chars = 1.0; 150–399 or 1801–3000 = 0.6; else 0 | yes |
| topic_relevance | 0.15 | topic keywords found in draft (share/0.6, capped at 1) | no |
| audience_relevance | 0.05 | an audience keyword appears | no |
| brand_voice | 0.10 | penalties for >1 “!”, ALL-CAPS words, >3 emoji, slang, missing brand name | no |
| hashtag_format | 0.10 | 3–5 unique tags matching `#[A-Za-z][A-Za-z0-9]{1,29}` | no |
| unsupported_claims | 0.15 | no boastful phrases or numbers absent from the source context | yes |
| prohibited_content | 0.15 | no built-in regulated phrases or `avoid:` constraints | yes |
| duplication | 0.05 | ideas distinct (Jaccard < 0.7) and no repeated lines | no |

This is a heuristic quality score, **not** a calibrated probability.
