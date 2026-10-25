"""Unit tests: validation checks and the confidence score (no HTTP)."""
import pytest

from app import guardrails
from app.agents import AgentGroup, HashtagAgent, IdeationAgent, select_idea
from app.schemas import Idea, LinkedInRequest


@pytest.fixture
def req(payload):
    return LinkedInRequest(**payload)


@pytest.fixture
def run(req):
    return AgentGroup().run(req)


def validate(req, run, draft=None, hashtags=None):
    return guardrails.validate(req, run.ideas, run.selected, run.draft if draft is None else draft,
                               run.hashtags if hashtags is None else hashtags)


def check(results, name):
    return next(c for c in results.checks if c.name == name)


def test_weights_sum_to_one():
    assert abs(sum(guardrails.WEIGHTS.values()) - 1.0) < 1e-9


def test_clean_draft_scores_full(req, run):
    results = validate(req, run)
    score, explanation = guardrails.compute_confidence(results)
    assert results.passed and score == 1.0
    assert "not a calibrated probability" in explanation


def test_ideas_are_distinct_and_selection_matches_objective(req):
    ideas, _ = IdeationAgent().run(req)
    assert len(ideas) == 4 and len({i.title for i in ideas}) == 4
    chosen = select_idea(ideas, "Build trust in our brand")
    assert chosen.angle == "brand-perspective" or chosen.id == 1


def test_hashtag_agent_output_is_valid(req, run):
    tags = HashtagAgent().run(req, run.selected, run.draft)
    assert 3 <= len(tags) <= 5 and len({t.lower() for t in tags}) == len(tags)


def test_empty_draft_is_blocking(req, run):
    results = validate(req, run, draft="")
    score, _ = guardrails.compute_confidence(results)
    assert not results.passed
    assert "required_fields" in results.blocking_failures and "length" in results.blocking_failures
    assert score <= guardrails.BLOCKING_CAP


def test_too_long_draft_fails_length(req, run):
    results = validate(req, run, draft="word " * 700)
    assert check(results, "length").score == 0.0


def test_unsupported_percentage_claim_blocks(req, run):
    results = validate(req, run, draft=run.draft + "\nWe cut fraud by 87% for every client.")
    assert check(results, "unsupported_claims").blocking
    assert guardrails.compute_confidence(results)[0] <= guardrails.BLOCKING_CAP


def test_number_from_source_context_is_allowed(payload):
    payload["context"] = "Our pilot covered 12 branches. Teams reviewed workflows."
    r = LinkedInRequest(**payload)
    run = AgentGroup().run(r)
    assert check(validate(r, run), "unsupported_claims").passed


def test_prohibited_phrase_blocks(req, run):
    results = validate(req, run, draft=run.draft + "\nEnjoy guaranteed returns with us.")
    assert check(results, "prohibited_content").blocking


def test_avoid_constraint_is_enforced(payload):
    payload["content_constraints"] = ["avoid: audit trails"]
    r = LinkedInRequest(**payload)
    run = AgentGroup().run(r)  # context mentions "audit trails" -> draft contains it
    assert check(validate(r, run), "prohibited_content").blocking


@pytest.mark.parametrize("tags", [["#a"], ["#One", "#Two"], ["One", "#Two", "#Three"],
                                  ["#One", "#one", "#Three"], ["#1Bad", "#Two", "#Three"]])
def test_bad_hashtags_fail(req, run, tags):
    assert not check(validate(req, run, hashtags=tags), "hashtag_format").passed


def test_brand_voice_penalises_shouting_and_exclamations(req, run):
    results = validate(req, run, draft=run.draft + "\nAMAZING RESULTS!! Wow!")
    assert not check(results, "brand_voice").passed


def test_duplicate_ideas_detected(req, run):
    dup = [Idea(id=1, title="Secure payments guide", angle="x", rationale="r"),
           Idea(id=2, title="Secure payments guide", angle="y", rationale="r")]
    results = guardrails.validate(req, dup, dup[0], run.draft, run.hashtags)
    assert not check(results, "duplication").passed


def test_off_topic_draft_fails_relevance(req, run):
    off = "Cats are lovely animals that enjoy sleeping in sunny spots all afternoon. " * 8 + "— FinEdge Mumbai"
    assert not check(validate(req, run, draft=off), "topic_relevance").passed
