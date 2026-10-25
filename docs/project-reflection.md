# Project reflection (draft – rewrite in your own words and add your real experience)

**Design decisions.** I chose a lightweight AutoGen-style pipeline instead of the Microsoft AutoGen framework so the system runs offline, is deterministic and is testable; the orchestrator records every hand-off between the Ideation, Drafting and Hashtag agents. The most important decision was treating publishing as a *permission*, not an output of quality: confidence, dry-run, validation and human approval must all agree, and the same rules are enforced both in n8n and inside the API.

**Challenges.** (Replace with your own.) Likely candidates: mapping API response fields to n8n expressions, Docker `localhost` networking, keeping the Slack webhook out of the exported workflow, deciding what a “confidence” score can honestly claim, and the fact that LinkedIn permissions differ between accounts.

**Trade-offs.** Rule-based scoring is explainable but cannot judge nuance; the Slack call goes through the API to protect secrets rather than using n8n's Slack node; approval is a flag rather than an interactive step.

**What I would measure next.** Time spent drafting, approval rate, and engagement after real posting — none of which this project measured. Expected benefits (less drafting time, more consistent voice) remain hypotheses until measured.

**What I learned.** (Add personal notes: e.g. debugging with the execution log, testing guardrails first, separating generation from publishing.)
