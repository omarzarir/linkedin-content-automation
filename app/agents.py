"""Three cooperating agents plus a small orchestrator.

IMPORTANT (honest labelling): this is a *lightweight AutoGen-style* design,
NOT the Microsoft AutoGen framework.  It copies the ideas that matter for the
course brief -- role-specialised agents, explicit message hand-offs, and a
group-chat style orchestrator -- using plain Python so it runs offline and
needs no paid API key.  When an LLM is configured, the Ideation and Drafting
agents ask it first and fall back to deterministic templates on any failure.

Agent contracts
    IdeationAgent : LinkedInRequest                  -> list[Idea]
    (selection)   : list[Idea] + objective           -> Idea
    DraftingAgent : LinkedInRequest + Idea           -> str (draft)
    HashtagAgent  : LinkedInRequest + Idea + draft   -> list[str]
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from app import llm
from app.schemas import AgentMessage, Idea, LinkedInRequest

STOPWORDS = {
    "about", "after", "also", "among", "because", "being", "between", "could", "every",
    "from", "have", "into", "more", "most", "other", "over", "should", "some", "such",
    "than", "that", "their", "them", "then", "there", "these", "they", "this", "those",
    "through", "under", "very", "what", "when", "where", "which", "while", "will",
    "with", "without", "would", "your", "for", "and", "the", "are", "our", "how",
}


def keywords(text: str, limit: int = 8) -> List[str]:
    """Lower-case content words (>=4 chars, no stop words), most frequent first."""
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9]{3,}", text.lower())
    counts: dict[str, int] = {}
    for token in tokens:
        if token not in STOPWORDS:
            counts[token] = counts.get(token, 0) + 1
    ordered = sorted(counts, key=lambda t: (-counts[t], tokens.index(t)))
    return ordered[:limit]


def _seed(text: str) -> int:
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest(), 16)


# --------------------------------------------------------------------------
# Ideation agent
# --------------------------------------------------------------------------
_IDEA_TEMPLATES = [
    ("explainer", "A plain-language guide to {topic}",
     "Builds understanding of {topic} for {audience}."),
    ("checklist", "{topic}: practical questions every team should ask",
     "Gives {audience} actionable prompts, which supports discussion."),
    ("thought-leadership", "Why {topic} deserves a place on the leadership agenda",
     "Positions {brand} as a thoughtful voice in {industry}."),
    ("brand-perspective", "Our perspective: {topic} through a customer-first lens",
     "Reinforces trust in {brand} by tying {topic} to customer outcomes."),
    ("myth-vs-reality", "Myth vs. reality: common assumptions about {topic}",
     "Corrects misconceptions and invites {audience} to share experience."),
]

_ANGLE_HINTS = {
    "explainer": ("educat", "awareness", "explain", "understand", "inform"),
    "checklist": ("discussion", "engage", "conversation", "practical", "action"),
    "thought-leadership": ("authority", "thought", "leadership", "position", "credib"),
    "brand-perspective": ("trust", "brand", "customer", "reputation", "relationship"),
    "myth-vs-reality": ("myth", "misconception", "debate", "challenge", "correct"),
}


class IdeationAgent:
    name = "IdeationAgent"

    def run(self, req: LinkedInRequest, count: int = 4) -> Tuple[List[Idea], str]:
        """Return (ideas, mode) where mode is 'llm' or 'deterministic'."""
        ideas = self._from_llm(req, count)
        if ideas:
            return ideas, "llm"
        return self._deterministic(req, count), "deterministic"

    def _deterministic(self, req: LinkedInRequest, count: int) -> List[Idea]:
        start = _seed(req.topic) % len(_IDEA_TEMPLATES)
        ideas: List[Idea] = []
        for i in range(count):
            angle, title, why = _IDEA_TEMPLATES[(start + i) % len(_IDEA_TEMPLATES)]
            fmt = dict(topic=req.topic, audience=req.target_audience,
                       brand=req.brand_name, industry=req.industry)
            ideas.append(Idea(id=i + 1, title=title.format(**fmt), angle=angle,
                              rationale=why.format(**fmt)))
        return ideas

    def _from_llm(self, req: LinkedInRequest, count: int) -> Optional[List[Idea]]:
        prompt = (
            f"Propose {count} distinct LinkedIn post ideas as a JSON array of objects with keys "
            f"title, angle, rationale. Brand: {req.brand_name} ({req.industry}). Voice: {req.brand_voice}. "
            f"Audience: {req.target_audience}. Topic: {req.topic}. Objective: {req.objective}. "
            "Do not invent statistics. Return JSON only."
        )
        text = llm.complete("You are a careful B2B content strategist.", prompt)
        if not text:
            return None
        try:
            match = re.search(r"\[.*\]", text, re.DOTALL)
            data = json.loads(match.group(0)) if match else []
            ideas = [
                Idea(id=i + 1, title=str(d["title"])[:200], angle=str(d.get("angle", "general"))[:60],
                     rationale=str(d.get("rationale", ""))[:300])
                for i, d in enumerate(data[:count])
            ]
            return ideas if len(ideas) >= 2 else None
        except Exception:  # noqa: BLE001 - malformed model output -> fallback
            return None


def select_idea(ideas: List[Idea], objective: str) -> Idea:
    """Pick the idea whose angle best matches the stated objective (ties: first)."""
    objective_lc = objective.lower()

    def score(idea: Idea) -> int:
        hints = _ANGLE_HINTS.get(idea.angle, ())
        return sum(1 for h in hints if h in objective_lc)

    return max(ideas, key=lambda idea: (score(idea), -idea.id))


# --------------------------------------------------------------------------
# Drafting agent
# --------------------------------------------------------------------------
_HOOKS = {
    "explainer": "A plain-language look at {topic} for {audience}.",
    "checklist": "Three questions worth asking about {topic}.",
    "thought-leadership": "{topic} is a leadership topic, not only a technical one.",
    "brand-perspective": "At {brand}, we look at {topic} through a customer-first lens.",
    "myth-vs-reality": "Let's separate assumptions from evidence on {topic}.",
}


class DraftingAgent:
    name = "DraftingAgent"

    def run(self, req: LinkedInRequest, idea: Idea) -> Tuple[str, str]:
        text = self._from_llm(req, idea)
        if text:
            return text, "llm"
        return self._deterministic(req, idea), "deterministic"

    def _deterministic(self, req: LinkedInRequest, idea: Idea) -> str:
        hook = _HOOKS.get(idea.angle, "{topic}: what matters for {audience}.").format(
            topic=req.topic, audience=req.target_audience, brand=req.brand_name)
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", req.context.strip()) if s.strip()]
        bullets = [f"• {s.rstrip('.')}" for s in sentences[:3]]
        if not bullets:
            bullets = [
                f"• What does success look like for {req.target_audience}?",
                f"• Which risks or trade-offs around {req.topic} deserve attention first?",
                "• Which decisions can be made today, and which need more information?",
            ]
        goal = f"Our goal with this conversation: {req.objective.rstrip('.')}."
        question = f"How is your team approaching {req.topic}? Share your perspective in the comments."
        lines = [hook, "", *bullets, "", goal, "", question, "", f"— {req.brand_name}"]
        return "\n".join(lines)

    def _from_llm(self, req: LinkedInRequest, idea: Idea) -> Optional[str]:
        constraints = "; ".join(req.content_constraints) or "none"
        prompt = (
            f"Write one LinkedIn post (400-1800 characters, plain text, at most one exclamation mark) for "
            f"{req.brand_name} ({req.industry}). Voice: {req.brand_voice}. Audience: {req.target_audience}. "
            f"Idea: {idea.title} ({idea.angle}). Objective: {req.objective}. "
            f"Use ONLY facts from this context; do not invent numbers or guarantees: {req.context or 'none'}. "
            f"Constraints: {constraints}. End with a question and the sign-off '— {req.brand_name}'. "
            "Do not include hashtags."
        )
        return llm.complete("You are a careful B2B copywriter for a regulated fintech brand.", prompt)


# --------------------------------------------------------------------------
# Hashtag agent
# --------------------------------------------------------------------------
def _camel(words: List[str]) -> str:
    return "".join(w.capitalize() for w in words)


class HashtagAgent:
    name = "HashtagAgent"

    def run(self, req: LinkedInRequest, idea: Idea, draft: str) -> List[str]:
        topic_kw = keywords(req.topic, 4)
        candidates: List[str] = []
        industry_words = re.findall(r"[A-Za-z0-9]+", req.industry)
        if industry_words:
            candidates.append("#" + _camel(industry_words))
        if len(topic_kw) >= 2:
            candidates.append("#" + _camel(topic_kw[:2]))
        # single keywords, skipping the two already merged into the bigram tag above
        singles = topic_kw[2:] if len(topic_kw) >= 2 else topic_kw
        candidates += ["#" + k.capitalize() for k in singles]
        brand_words = re.findall(r"[A-Za-z0-9]+", req.brand_name)
        if brand_words:
            candidates.append("#" + _camel(brand_words))
        candidates += ["#Leadership", "#Innovation", "#DigitalTransformation"]

        seen: set[str] = set()
        tags: List[str] = []
        for tag in candidates:
            if re.fullmatch(r"#[A-Za-z][A-Za-z0-9]{1,29}", tag) and tag.lower() not in seen:
                seen.add(tag.lower())
                tags.append(tag)
            if len(tags) == 5:
                break
        return tags


# --------------------------------------------------------------------------
# Orchestrator (the "group chat")
# --------------------------------------------------------------------------
@dataclass
class AgentRun:
    ideas: List[Idea]
    selected: Idea
    draft: str
    hashtags: List[str]
    mode: str
    trace: List[AgentMessage] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class AgentGroup:
    """Runs Ideation -> selection -> Drafting -> Hashtag and records each hand-off."""

    def __init__(self) -> None:
        self.ideation = IdeationAgent()
        self.drafting = DraftingAgent()
        self.hashtag = HashtagAgent()

    def run(self, req: LinkedInRequest) -> AgentRun:
        trace: List[AgentMessage] = []
        warnings: List[str] = []

        ideas, idea_mode = self.ideation.run(req)
        trace.append(AgentMessage(step=1, sender="Orchestrator", recipient=self.ideation.name,
                                  summary=f"Brief received: topic='{req.topic}', objective='{req.objective}'"))
        selected = select_idea(ideas, req.objective)
        trace.append(AgentMessage(step=2, sender=self.ideation.name, recipient="Orchestrator",
                                  summary=f"{len(ideas)} ideas proposed; selected #{selected.id} "
                                          f"({selected.angle}) for the objective"))

        draft, draft_mode = self.drafting.run(req, selected)
        trace.append(AgentMessage(step=3, sender="Orchestrator", recipient=self.drafting.name,
                                  summary=f"Selected idea '{selected.title}' handed over for drafting"))
        trace.append(AgentMessage(step=4, sender=self.drafting.name, recipient="Orchestrator",
                                  summary=f"Draft produced ({len(draft)} characters)"))

        hashtags = self.hashtag.run(req, selected, draft)
        trace.append(AgentMessage(step=5, sender="Orchestrator", recipient=self.hashtag.name,
                                  summary="Selected idea and draft handed over for hashtag generation"))
        trace.append(AgentMessage(step=6, sender=self.hashtag.name, recipient="Orchestrator",
                                  summary=f"{len(hashtags)} hashtags produced"))

        if llm.llm_enabled() and (idea_mode != "llm" or draft_mode != "llm"):
            warnings.append("LLM configured but unavailable or returned unusable output; "
                            "deterministic fallback used for at least one agent.")
        mode = "llm" if "llm" in (idea_mode, draft_mode) else "deterministic"
        return AgentRun(ideas, selected, draft, hashtags, mode, trace, warnings)
