"""Pydantic request/response models: the contract between n8n and the service."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LinkedInRequest(BaseModel):
    """Brand configuration + topic context sent by the n8n HTTP Request node."""

    model_config = ConfigDict(extra="forbid")

    brand_name: str = Field(min_length=2, max_length=80, examples=["FinEdge Mumbai"])
    industry: str = Field(min_length=2, max_length=80, examples=["Fintech"])
    brand_voice: str = Field(
        min_length=3,
        max_length=300,
        examples=["Professional, clear, optimistic and jargon-light"],
    )
    target_audience: str = Field(
        min_length=3, max_length=200, examples=["CFOs and finance leaders at Indian SMEs"]
    )
    topic: str = Field(min_length=3, max_length=200, examples=["Secure digital payments for SMEs"])
    context: str = Field(
        default="",
        max_length=2000,
        description="Source material the draft may rely on. Facts not present here are treated as unsupported.",
    )
    objective: str = Field(
        min_length=3, max_length=300, examples=["Educate the audience and start a discussion"]
    )
    content_constraints: List[str] = Field(
        default_factory=list,
        max_length=20,
        description='Free-text rules. Entries starting with "avoid:" are enforced as prohibited phrases.',
    )
    dry_run: bool = True

    @field_validator("brand_name", "industry", "brand_voice", "target_audience", "topic", "objective")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("content_constraints")
    @classmethod
    def _constraint_length(cls, value: List[str]) -> List[str]:
        cleaned = []
        for item in value:
            if len(item) > 200:
                raise ValueError("each constraint must be at most 200 characters")
            if item.strip():
                cleaned.append(item.strip())
        return cleaned


class Idea(BaseModel):
    id: int
    title: str
    angle: str
    rationale: str


class ValidationCheck(BaseModel):
    name: str
    passed: bool
    score: float = Field(ge=0.0, le=1.0)
    weight: float = Field(ge=0.0, le=1.0)
    blocking: bool = False
    detail: str


class ValidationResults(BaseModel):
    passed: bool
    checks: List[ValidationCheck]
    blocking_failures: List[str]


class AgentMessage(BaseModel):
    """One hand-off between agents; shows how outputs flow downstream."""

    step: int
    sender: str
    recipient: str
    summary: str


class LinkedInResponse(BaseModel):
    request_id: str
    status: str = Field(description='"success" or "validation_failed"')
    mode: str = Field(description='"deterministic" or "llm"')
    generated_at: str
    ideas: List[Idea]
    selected_idea: Idea
    draft: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    confidence_explanation: str
    hashtags: List[str]
    validation_results: ValidationResults
    warnings: List[str] = Field(default_factory=list)
    agent_trace: List[AgentMessage] = Field(default_factory=list)


# --- workflow support endpoints ---------------------------------------------


class LogRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str = Field(min_length=1, max_length=64)
    stage: str = Field(default="workflow", max_length=40)
    topic: str = Field(default="", max_length=200)
    draft: str = Field(default="", max_length=3500)
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    validation_status: str = Field(default="unknown", max_length=40)
    dry_run: bool = True
    approval_status: str = Field(default="pending", max_length=40)
    route: str = Field(default="unknown", max_length=60)
    publishing_status: str = Field(default="not_attempted", max_length=40)
    error_details: str = Field(default="", max_length=1000)


class SlackNotifyRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str = Field(min_length=1, max_length=64)
    brand_name: str = Field(default="", max_length=80)
    topic: str = Field(default="", max_length=200)
    draft: str = Field(min_length=1, max_length=3500)
    hashtags: List[str] = Field(default_factory=list, max_length=10)
    confidence_score: float = Field(ge=0.0, le=1.0)
    validation_status: str = Field(default="unknown", max_length=40)
    route: str = Field(default="slack_dry_run", max_length=60)
    dry_run: bool = True


class PublishRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str = Field(min_length=1, max_length=64)
    draft: str = Field(default="", max_length=3500)
    hashtags: List[str] = Field(default_factory=list, max_length=10)
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    validation_passed: bool = False
    dry_run: bool = True
    human_approved: bool = False
    route: str = Field(default="publish_attempt", max_length=60)
