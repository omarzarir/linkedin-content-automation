#!/usr/bin/env python3
"""Generate n8n/linkedin_content_workflow.json.

The workflow is generated from Python so node names, connections and
expressions stay consistent; tests/test_workflow_structure.py validates the
result.  Run:  python scripts/build_workflow.py
"""

import json
import pathlib
import uuid

OUT = pathlib.Path(__file__).resolve().parent.parent / "n8n" / "linkedin_content_workflow.json"
NS = uuid.UUID("6f1c2f0e-8f6e-4a57-9a1b-3a7a5a0c0001")  # deterministic IDs -> stable diffs


def nid(name: str) -> str:
    return str(uuid.uuid5(NS, name))


nodes = []
connections = {}


def add(name, type_, version, params, pos, **extra):
    nodes.append({"parameters": params, "id": nid(name), "name": name, "type": type_,
                  "typeVersion": version, "position": pos, **extra})


def link(src, dst, output=0):
    outs = connections.setdefault(src, {"main": []})["main"]
    while len(outs) <= output:
        outs.append([])
    outs[output].append({"node": dst, "type": "main", "index": 0})


def assign(name, value, type_="string"):
    return {"id": nid("assign-" + name + str(value)[:20]), "name": name, "value": value, "type": type_}


def set_node(name, assignments, pos, include_other=False):
    add(name, "n8n-nodes-base.set", 3.4,
        {"assignments": {"assignments": assignments},
         "includeOtherFields": include_other, "options": {}}, pos)


API = "={{ $('Brand Config').first().json.api_base_url }}"

# ---- triggers --------------------------------------------------------------
add("Schedule Trigger (Tue/Thu 09:00)", "n8n-nodes-base.scheduleTrigger", 1.2,
    {"rule": {"interval": [{"field": "weeks", "weeksInterval": 1, "triggerAtDay": [2, 4],
                            "triggerAtHour": 9, "triggerAtMinute": 0}]}}, [0, 0])
add("Manual Trigger (testing)", "n8n-nodes-base.manualTrigger", 1, {}, [0, 200])

# ---- configuration ---------------------------------------------------------
set_node("Brand Config", [
    assign("api_base_url", "http://linkedin-api:8000"),
    assign("brand_name", "FinEdge Mumbai"),
    assign("industry", "Fintech"),
    assign("brand_voice", "Professional, clear, optimistic and jargon-light"),
    assign("target_audience", "CFOs and finance leaders at Indian SMEs"),
    assign("confidence_threshold", 0.8, "number"),
    assign("dry_run", True, "boolean"),
    assign("human_approved", False, "boolean"),
], [260, 100])

set_node("Topic Context", [
    assign("topic", "Secure digital payments for SMEs"),
    assign("context", "Digital payments are becoming central to how SMEs get paid. "
                      "Strong authentication and clear audit trails help finance teams reduce operational risk. "
                      "Teams benefit from reviewing their payment workflows regularly."),
    assign("objective", "Educate the audience and start a discussion"),
    assign("content_constraints", json.dumps(["avoid: guaranteed returns", "No investment advice"]), "array"),
], [500, 100], include_other=True)

# ---- microservice call -----------------------------------------------------
body = ("={{ JSON.stringify({ brand_name: $json.brand_name, industry: $json.industry, "
        "brand_voice: $json.brand_voice, target_audience: $json.target_audience, topic: $json.topic, "
        "context: $json.context, objective: $json.objective, "
        "content_constraints: $json.content_constraints, dry_run: $json.dry_run }) }}")
add("AutoGen Microservice (/linkedin)", "n8n-nodes-base.httpRequest", 4.2,
    {"method": "POST", "url": "={{ $json.api_base_url }}/linkedin", "sendBody": True,
     "contentType": "json", "specifyBody": "json", "jsonBody": body,
     "options": {"timeout": 60000}},
    [740, 100], onError="continueErrorOutput", retryOnFail=True, maxTries=2, waitBetweenTries=2000)

# ---- compose final ---------------------------------------------------------
TC = "$('Topic Context').first().json"
set_node("Compose Final", [
    assign("request_id", "={{ $json.request_id }}"),
    assign("brand_name", f"={{{{ {TC}.brand_name }}}}"),
    assign("topic", f"={{{{ {TC}.topic }}}}"),
    assign("draft", "={{ $json.draft }}"),
    assign("hashtags", "={{ $json.hashtags }}", "array"),
    assign("final_post", '={{ $json.draft + "\\n\\n" + $json.hashtags.join(" ") }}'),
    assign("confidence_score", "={{ $json.confidence_score }}", "number"),
    assign("validation_status", '={{ $json.validation_results.passed ? "passed" : "failed" }}'),
    assign("validation_passed", "={{ $json.validation_results.passed }}", "boolean"),
    assign("confidence_threshold", f"={{{{ {TC}.confidence_threshold }}}}", "number"),
    assign("dry_run", f"={{{{ {TC}.dry_run }}}}", "boolean"),
    assign("human_approved", f"={{{{ {TC}.human_approved }}}}", "boolean"),
], [980, 0])

# ---- gates -----------------------------------------------------------------
add("Confidence Threshold Check", "n8n-nodes-base.if", 2.2, {
    "conditions": {
        "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
        "conditions": [
            {"id": nid("c1"), "leftValue": "={{ $json.confidence_score }}",
             "rightValue": "={{ $json.confidence_threshold }}",
             "operator": {"type": "number", "operation": "gte"}},
            {"id": nid("c2"), "leftValue": "={{ $json.validation_passed }}", "rightValue": "",
             "operator": {"type": "boolean", "operation": "true", "singleValue": True}},
        ],
        "combinator": "and"}, "options": {}}, [1220, 0])

add("Dry-Run & Approval Gate", "n8n-nodes-base.if", 2.2, {
    "conditions": {
        "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
        "conditions": [
            {"id": nid("g1"), "leftValue": "={{ $json.dry_run }}", "rightValue": "",
             "operator": {"type": "boolean", "operation": "false", "singleValue": True}},
            {"id": nid("g2"), "leftValue": "={{ $json.human_approved }}", "rightValue": "",
             "operator": {"type": "boolean", "operation": "true", "singleValue": True}},
        ],
        "combinator": "and"}, "options": {}}, [1460, -100])

set_node("Route: Low Confidence Review", [assign("route", "review_low_confidence")],
         [1460, 160], include_other=True)
set_node("Route: Slack Review", [
    assign("route", '={{ $json.dry_run ? "slack_dry_run" : "slack_awaiting_approval" }}')],
    [1700, 40], include_other=True)

# ---- outputs ---------------------------------------------------------------
slack_body = ("={{ JSON.stringify({ request_id: $json.request_id, brand_name: $json.brand_name, "
              "topic: $json.topic, draft: $json.draft, hashtags: $json.hashtags, "
              "confidence_score: $json.confidence_score, validation_status: $json.validation_status, "
              "route: $json.route, dry_run: $json.dry_run }) }}")
add("Slack Notification (Dry-Run Review)", "n8n-nodes-base.httpRequest", 4.2,
    {"method": "POST", "url": API + "/notify/slack", "sendBody": True, "contentType": "json",
     "specifyBody": "json", "jsonBody": slack_body, "options": {"timeout": 15000}},
    [1940, 100], onError="continueRegularOutput")

pub_body = ("={{ JSON.stringify({ request_id: $json.request_id, draft: $json.draft, "
            "hashtags: $json.hashtags, confidence_score: $json.confidence_score, "
            "validation_passed: $json.validation_passed, dry_run: $json.dry_run, "
            "human_approved: $json.human_approved, route: \"publish_attempt\" }) }}")
add("LinkedIn Publishing (disabled by default)", "n8n-nodes-base.httpRequest", 4.2,
    {"method": "POST", "url": API + "/publish", "sendBody": True, "contentType": "json",
     "specifyBody": "json", "jsonBody": pub_body, "options": {"timeout": 30000}},
    [1700, -240], onError="continueRegularOutput")

# ---- logging ---------------------------------------------------------------
CF = "$('Compose Final').first().json"
set_node("Build Log Record", [
    assign("request_id", f"={{{{ {CF}.request_id }}}}"),
    assign("stage", "workflow"),
    assign("topic", f"={{{{ {CF}.topic }}}}"),
    assign("draft", f"={{{{ {CF}.draft }}}}"),
    assign("confidence_score", f"={{{{ {CF}.confidence_score }}}}", "number"),
    assign("validation_status", f"={{{{ {CF}.validation_status }}}}"),
    assign("dry_run", f"={{{{ {CF}.dry_run }}}}", "boolean"),
    assign("approval_status", f'={{{{ {CF}.human_approved ? "approved" : "pending" }}}}'),
    assign("route", '={{ $json.route ?? ($json.error ? "delivery_error" : "unknown") }}'),
    assign("publishing_status", '={{ $json.publishing_status ?? "not_attempted" }}'),
    assign("error_details", '={{ $json.error ? JSON.stringify($json.error).slice(0, 500) : "" }}'),
], [2180, 0])

log_body = "={{ JSON.stringify($json) }}"
add("Log Execution (SQLite via /log)", "n8n-nodes-base.httpRequest", 4.2,
    {"method": "POST", "url": API + "/log", "sendBody": True, "contentType": "json",
     "specifyBody": "json", "jsonBody": log_body, "options": {"timeout": 15000}},
    [2420, 0])

# ---- error path ------------------------------------------------------------
set_node("Handle Generation Error", [
    assign("request_id", '={{ "error-" + $execution.id }}'),
    assign("stage", "workflow"),
    assign("topic", "={{ $('Topic Context').first().json.topic }}"),
    assign("draft", ""),
    assign("validation_status", "error"),
    assign("dry_run", "={{ $('Brand Config').first().json.dry_run }}", "boolean"),
    assign("approval_status", "not_applicable"),
    assign("route", "error_blocked"),
    assign("publishing_status", "not_attempted"),
    assign("error_details", "={{ JSON.stringify($json).slice(0, 500) }}"),
], [980, 320])
add("Log Error (SQLite via /log)", "n8n-nodes-base.httpRequest", 4.2,
    {"method": "POST", "url": API + "/log", "sendBody": True, "contentType": "json",
     "specifyBody": "json", "jsonBody": log_body, "options": {"timeout": 15000}},
    [1220, 320])

# ---- wiring ----------------------------------------------------------------
link("Schedule Trigger (Tue/Thu 09:00)", "Brand Config")
link("Manual Trigger (testing)", "Brand Config")
link("Brand Config", "Topic Context")
link("Topic Context", "AutoGen Microservice (/linkedin)")
link("AutoGen Microservice (/linkedin)", "Compose Final", 0)
link("AutoGen Microservice (/linkedin)", "Handle Generation Error", 1)
link("Compose Final", "Confidence Threshold Check")
link("Confidence Threshold Check", "Dry-Run & Approval Gate", 0)
link("Confidence Threshold Check", "Route: Low Confidence Review", 1)
link("Dry-Run & Approval Gate", "LinkedIn Publishing (disabled by default)", 0)
link("Dry-Run & Approval Gate", "Route: Slack Review", 1)
link("Route: Low Confidence Review", "Slack Notification (Dry-Run Review)")
link("Route: Slack Review", "Slack Notification (Dry-Run Review)")
link("Slack Notification (Dry-Run Review)", "Build Log Record")
link("LinkedIn Publishing (disabled by default)", "Build Log Record")
link("Build Log Record", "Log Execution (SQLite via /log)")
link("Handle Generation Error", "Log Error (SQLite via /log)")

workflow = {
    "name": "FinEdge LinkedIn Content Automation",
    "nodes": nodes,
    "connections": connections,
    "active": False,
    "settings": {"executionOrder": "v1"},
    "pinData": {},
    "meta": {"templateCredsSetupCompleted": True},
}

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(workflow, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"wrote {OUT} ({len(nodes)} nodes)")
