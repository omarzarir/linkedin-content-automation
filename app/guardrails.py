"""Validation checks and the documented confidence score.

The confidence score is a *rule-based quality score* between 0 and 1:

    confidence = round( sum(weight_i * score_i), 2 )
    if any blocking check failed: confidence = min(confidence, 0.40)

It is NOT a calibrated probability that the post is correct.  It exists so
the approval gate has one number to compare with CONFIDENCE_THRESHOLD, and
even a score of 1.00 never bypasses the human-approval requirement.
"""

from __future__ import annotations

import re
from typing import List, Tuple

from app.agents import keywords
from app.schemas import Idea, LinkedInRequest, ValidationCheck, ValidationResults

WEIGHTS = {
    "required_fields": 0.15,
    "length": 0.10,
    "topic_relevance": 0.15,
    "audience_relevance": 0.05,
    "brand_voice": 0.10,
    "hashtag_format": 0.10,
    "unsupported_claims": 0.15,
    "prohibited_content": 0.15,
    "duplication": 0.05,
}
assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9

BLOCKING_CAP = 0.40
HASHTAG_RE = re.compile(r"#[A-Za-z][A-Za-z0-9]{1,29}")

# Regulated-finance phrases that must never appear in an automated post.
PROHIBITED_PHRASES = [
    "guaranteed returns", "guaranteed profit", "guaranteed income", "risk-free", "risk free",
    "get rich", "double your money", "insider tip", "sure shot", "buy now",
    "investment advice", "financial advice",
]
# Boastful/unverifiable claims; allowed only if the source context contains them.
UNSUPPORTED_PHRASES = [
    "best in the world", "#1", "number one", "market leader", "proven to",
    "industry-leading", "revolutionary", "100%", "always works", "never fails",
]
SLANG = ["lol", "omg", "gonna", "wanna", "dude", "bro "]
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def _source_text(req: LinkedInRequest) -> str:
    return " ".join([req.topic, req.context, req.objective, req.brand_voice,
                     req.target_audience, " ".join(req.content_constraints)]).lower()


def _avoid_phrases(req: LinkedInRequest) -> List[str]:
    phrases = []
    for item in req.content_constraints:
        if item.lower().startswith("avoid:"):
            phrase = item.split(":", 1)[1].strip().lower()
            if phrase:
                phrases.append(phrase)
    return phrases


def _jaccard(a: str, b: str) -> float:
    ta, tb = set(re.findall(r"[a-z]{3,}", a.lower())), set(re.findall(r"[a-z]{3,}", b.lower()))
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def _check(name: str, score: float, detail: str, passed_at: float = 1.0, blocking_when_zero: bool = False) -> ValidationCheck:
    score = max(0.0, min(1.0, round(score, 2)))
    return ValidationCheck(
        name=name, passed=score >= passed_at, score=score, weight=WEIGHTS[name],
        blocking=blocking_when_zero and score == 0.0, detail=detail)


def validate(req: LinkedInRequest, ideas: List[Idea], selected: Idea,
             draft: str, hashtags: List[str]) -> ValidationResults:
    checks: List[ValidationCheck] = []
    text = draft or ""
    text_lc = text.lower()
    source = _source_text(req)

    # 1. required fields / malformed or empty draft
    missing = [n for n, ok in (("draft", bool(text.strip())), ("ideas", len(ideas) >= 2),
                               ("selected_idea", selected is not None), ("hashtags", bool(hashtags))) if not ok]
    checks.append(_check("required_fields", 0.0 if missing else 1.0,
                         f"missing: {', '.join(missing)}" if missing else "draft, ideas, selected idea and hashtags present",
                         blocking_when_zero=True))

    # 2. length (LinkedIn allows up to 3,000 characters)
    n = len(text.strip())
    if 400 <= n <= 1800:
        score, detail = 1.0, f"{n} characters (ideal range 400-1800)"
    elif 150 <= n < 400 or 1800 < n <= 3000:
        score, detail = 0.6, f"{n} characters (acceptable, outside ideal 400-1800)"
    else:
        score, detail = 0.0, f"{n} characters (must be 150-3000)"
    checks.append(_check("length", score, detail, passed_at=0.6, blocking_when_zero=True))

    # 3. topic relevance
    topic_kw = keywords(req.topic, 6)
    if topic_kw:
        share = sum(1 for k in topic_kw if k in text_lc) / len(topic_kw)
        score = min(1.0, share / 0.6)
        detail = f"{round(share * 100)}% of topic keywords appear in the draft"
    else:
        score, detail = 0.5, "topic has no distinctive keywords to compare"
    checks.append(_check("topic_relevance", score, detail, passed_at=0.5))

    # 4. audience relevance
    aud_kw = keywords(req.target_audience, 6)
    hit = [k for k in aud_kw if k in text_lc]
    checks.append(_check("audience_relevance", 1.0 if hit or not aud_kw else 0.4,
                         f"audience terms found: {', '.join(hit) or 'none'}", passed_at=0.5))

    # 5. brand voice heuristics
    penalty, notes = 0.0, []
    if text.count("!") > 1:
        penalty += 0.3; notes.append("more than one exclamation mark")
    if re.search(r"\b[A-Z]{6,}\b", text):
        penalty += 0.3; notes.append("shouting (all-caps word)")
    if len(EMOJI_RE.findall(text)) > 3:
        penalty += 0.2; notes.append("more than 3 emoji")
    if any(s in text_lc for s in SLANG):
        penalty += 0.3; notes.append("slang inconsistent with a professional brand")
    if req.brand_name.lower() not in text_lc:
        penalty += 0.2; notes.append("brand name not present")
    checks.append(_check("brand_voice", 1.0 - penalty,
                         "; ".join(notes) or "tone markers consistent with brand voice", passed_at=0.7))

    # 6. hashtag format and limits
    problems = []
    if not 3 <= len(hashtags) <= 5:
        problems.append(f"{len(hashtags)} hashtags (need 3-5)")
    bad = [h for h in hashtags if not HASHTAG_RE.fullmatch(h)]
    if bad:
        problems.append(f"invalid format: {', '.join(bad)}")
    if len({h.lower() for h in hashtags}) != len(hashtags):
        problems.append("duplicate hashtags")
    checks.append(_check("hashtag_format", 0.0 if problems else 1.0,
                         "; ".join(problems) or f"{len(hashtags)} valid, unique hashtags"))

    # 7. unsupported factual claims
    claims = [p for p in UNSUPPORTED_PHRASES if p in text_lc and p not in source]
    numbers = [m for m in re.findall(r"\d+(?:[.,]\d+)?\s?%?", text) if m.strip() and m.strip() not in source]
    found = claims + [f"number '{m.strip()}' not in source context" for m in numbers]
    checks.append(_check("unsupported_claims", 0.0 if found else 1.0,
                         "; ".join(found) or "no unsupported claims or unsourced numbers",
                         blocking_when_zero=True))

    # 8. prohibited / restricted content (built-in + "avoid:" constraints)
    banned = PROHIBITED_PHRASES + _avoid_phrases(req)
    hits = [p for p in banned if p in text_lc or any(p in h.lower() for h in hashtags)]
    checks.append(_check("prohibited_content", 0.0 if hits else 1.0,
                         f"prohibited phrases found: {', '.join(hits)}" if hits else "no prohibited phrases",
                         blocking_when_zero=True))

    # 9. duplicate / repetitive ideas or lines
    dup_pairs = [(a.id, b.id) for i, a in enumerate(ideas) for b in ideas[i + 1:]
                 if _jaccard(a.title, b.title) >= 0.7]
    lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) > 20]
    repeated = len(lines) != len(set(lines))
    dup_issue = bool(dup_pairs) or repeated
    checks.append(_check("duplication", 0.5 if dup_issue else 1.0,
                         "similar ideas or repeated lines detected" if dup_issue else "ideas distinct, no repeated lines",
                         passed_at=1.0))

    blocking = [c.name for c in checks if c.blocking]
    return ValidationResults(passed=all(c.passed for c in checks) and not blocking,
                             checks=checks, blocking_failures=blocking)


def compute_confidence(results: ValidationResults) -> Tuple[float, str]:
    raw = sum(c.weight * c.score for c in results.checks)
    score = round(raw, 2)
    capped = False
    if results.blocking_failures:
        capped = score > BLOCKING_CAP
        score = min(score, BLOCKING_CAP)
    parts = ", ".join(f"{c.name} {c.score:.2f}x{c.weight:.2f}" for c in results.checks)
    explanation = (
        f"Rule-based quality score = sum(weight x check score) = {round(raw, 2):.2f}. Components: {parts}."
    )
    if results.blocking_failures:
        explanation += (f" Blocking failure(s): {', '.join(results.blocking_failures)}; "
                        f"score capped at {BLOCKING_CAP:.2f}" + (" (cap applied)." if capped else "."))
    explanation += " This is a heuristic quality score, not a calibrated probability of correctness."
    return score, explanation
