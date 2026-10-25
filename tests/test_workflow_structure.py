"""Static validation of the n8n workflow export against the real API schema.

This does NOT execute n8n.  It checks structure, wiring and that every
expression reading the microservice response uses a field that exists.
"""
import json
import pathlib
import re

import pytest

from app.schemas import LinkedInResponse, ValidationResults

WF_PATH = pathlib.Path(__file__).resolve().parent.parent / "n8n" / "linkedin_content_workflow.json"
REQUIRED = ["Brand Config", "Topic Context", "AutoGen Microservice (/linkedin)", "Compose Final",
            "Confidence Threshold Check", "Dry-Run & Approval Gate", "Slack Notification (Dry-Run Review)",
            "LinkedIn Publishing (disabled by default)", "Log Execution (SQLite via /log)", "Handle Generation Error"]


@pytest.fixture(scope="module")
def wf():
    return json.loads(WF_PATH.read_text())


def test_required_nodes_present(wf):
    names = {n["name"] for n in wf["nodes"]}
    assert set(REQUIRED) <= names
    assert any(n["type"] == "n8n-nodes-base.scheduleTrigger" for n in wf["nodes"])


def test_ids_and_names_unique(wf):
    assert len({n["id"] for n in wf["nodes"]}) == len(wf["nodes"])
    assert len({n["name"] for n in wf["nodes"]}) == len(wf["nodes"])


def test_connections_reference_existing_nodes(wf):
    names = {n["name"] for n in wf["nodes"]}
    for src, outs in wf["connections"].items():
        assert src in names
        for branch in outs["main"]:
            for edge in branch:
                assert edge["node"] in names


def test_every_node_reachable_from_a_trigger(wf):
    triggers = [n["name"] for n in wf["nodes"] if "Trigger" in n["type"] or n["type"].endswith("Trigger")]
    seen, stack = set(), list(triggers)
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        for branch in wf["connections"].get(cur, {}).get("main", []):
            stack += [e["node"] for e in branch]
    assert seen == {n["name"] for n in wf["nodes"]}


def test_http_request_has_timeout_and_error_output(wf):
    node = next(n for n in wf["nodes"] if n["name"] == "AutoGen Microservice (/linkedin)")
    assert node["parameters"]["options"]["timeout"] >= 10000
    assert node["onError"] == "continueErrorOutput"
    assert len(wf["connections"][node["name"]]["main"]) == 2  # success + error outputs


def test_if_nodes_have_true_and_false_branches(wf):
    for name in ("Confidence Threshold Check", "Dry-Run & Approval Gate"):
        assert len(wf["connections"][name]["main"]) == 2 and all(wf["connections"][name]["main"])


def test_publishing_only_reachable_through_both_gates(wf):
    # the only edge into the publish node must come from the TRUE output of the approval gate
    incoming = [(s, i) for s, o in wf["connections"].items() for i, br in enumerate(o["main"])
                for e in br if e["node"] == "LinkedIn Publishing (disabled by default)"]
    assert incoming == [("Dry-Run & Approval Gate", 0)]
    gate = next(n for n in wf["nodes"] if n["name"] == "Dry-Run & Approval Gate")
    ops = {(c["leftValue"], c["operator"]["operation"]) for c in gate["parameters"]["conditions"]["conditions"]}
    assert ops == {("={{ $json.dry_run }}", "false"), ("={{ $json.human_approved }}", "true")}
    assert gate["parameters"]["conditions"]["combinator"] == "and"
    into_gate = [s for s, o in wf["connections"].items() for br in o["main"] for e in br if e["node"] == gate["name"]]
    assert into_gate == [("Confidence Threshold Check")]
    thr_in = [(s, i) for s, o in wf["connections"].items() for i, br in enumerate(o["main"])
              for e in br if e["node"] == "Dry-Run & Approval Gate"]
    assert thr_in == [("Confidence Threshold Check", 0)]


def test_no_code_nodes_and_no_secrets(wf):
    text = json.dumps(wf)
    assert "n8n-nodes-base.code" not in text and "n8n-nodes-base.function" not in text
    assert "credentials" not in wf and not any("credentials" in n for n in wf["nodes"])
    assert not re.search(r"hooks\.slack\.com|Bearer |sk-[A-Za-z0-9]{10,}", text)


def test_response_expressions_match_api_schema(wf):
    """Fields read from the HTTP node output ($json.* in Compose Final) must exist in LinkedInResponse."""
    compose = next(n for n in wf["nodes"] if n["name"] == "Compose Final")
    top = set(LinkedInResponse.model_fields)
    nested_validation = set(ValidationResults.model_fields)
    for a in compose["parameters"]["assignments"]["assignments"]:
        value = str(a["value"])
        if "$('" in value:  # reads another node, not the API response
            continue
        for m in re.finditer(r"\$json\.([A-Za-z_]+)(?:\.([A-Za-z_]+))?", value):
            assert m.group(1) in top, f"{a['name']}: unknown response field {m.group(1)}"
            if m.group(1) == "validation_results" and m.group(2):
                assert m.group(2) in nested_validation


def test_request_body_fields_match_api_request(wf):
    from app.schemas import LinkedInRequest
    node = next(n for n in wf["nodes"] if n["name"] == "AutoGen Microservice (/linkedin)")
    sent = set(re.findall(r"(\w+): \$json\.\w+", node["parameters"]["jsonBody"]))
    assert sent == set(LinkedInRequest.model_fields)


def test_log_and_slack_bodies_match_endpoint_models(wf):
    from app.schemas import LogRecord, SlackNotifyRequest, PublishRequest
    build = next(n for n in wf["nodes"] if n["name"] == "Build Log Record")
    assert {a["name"] for a in build["parameters"]["assignments"]["assignments"]} <= set(LogRecord.model_fields)
    for node_name, model in (("Slack Notification (Dry-Run Review)", SlackNotifyRequest),
                             ("LinkedIn Publishing (disabled by default)", PublishRequest)):
        node = next(n for n in wf["nodes"] if n["name"] == node_name)
        sent = set(re.findall(r"(\w+): \$json\.\w+", node["parameters"]["jsonBody"]))
        assert sent <= set(model.model_fields)


def test_safe_defaults_in_config_nodes(wf):
    cfg = {a["name"]: a["value"] for n in wf["nodes"] if n["name"] == "Brand Config"
           for a in n["parameters"]["assignments"]["assignments"]}
    assert cfg["dry_run"] is True and cfg["human_approved"] is False and cfg["confidence_threshold"] == 0.8
