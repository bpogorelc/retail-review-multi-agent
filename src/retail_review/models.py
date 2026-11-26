from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Decision(str, Enum):
    FLAG_FOR_REVIEW = "flag_for_review"
    NO_MATERIAL_RISE = "no_material_rise"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class QualityRecommendation(str, Enum):
    ROUTE_EXISTING_CASE = "route_existing_case"
    OPEN_NEW_INVESTIGATION = "open_new_investigation"
    UNCERTAIN = "uncertain"
    INCOMPLETE = "incomplete"


class PeriodStats(BaseModel):
    week: str
    total_reviews: int
    topic_mentions: int
    rate: float | None
    review_ids: list[str] = Field(default_factory=list)


class RateComparison(BaseModel):
    sku: str
    topic: str
    baseline: PeriodStats
    current: PeriodStats
    percentage_point_change: float | None
    decision: Decision
    rationale: str


class SupportingReview(BaseModel):
    review_id: str
    sku: str
    week: str
    topic: str
    text: str


class ToolError(BaseModel):
    error: str
    code: str
    details: dict[str, Any] = Field(default_factory=dict)


class EvidenceBrief(BaseModel):
    correlation_id: str
    mode: Literal["offline", "live"]
    sku: str
    topic: str
    baseline_week: str
    current_week: str
    baseline_total: int
    baseline_mentions: int
    baseline_rate: float | None
    current_total: int
    current_mentions: int
    current_rate: float | None
    percentage_point_change: float | None
    decision: Decision
    evidence_review_ids: list[str]
    evidence_excerpts: list[SupportingReview]
    summary: str
    caveats: list[str] = Field(default_factory=list)
    quality_referral: "QualityReferral | None" = None
    status: Literal["complete", "evidence_unavailable", "quality_incomplete"] = "complete"
    tools_used: list[str] = Field(default_factory=list)

    @field_validator("evidence_review_ids")
    @classmethod
    def _unique_ids(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(value))


class QualityReferral(BaseModel):
    requested: bool
    endpoint: str | None = None
    skill_id: str | None = None
    recommendation: QualityRecommendation | None = None
    cited_return_ids: list[str] = Field(default_factory=list)
    cited_case_ids: list[str] = Field(default_factory=list)
    owner: str | None = None
    reason: str | None = None
    specialist_status: Literal["ok", "uncertain", "incomplete", "skipped"] = "skipped"
    raw_response_preview: str | None = None


class QualityInvestigationResult(BaseModel):
    correlation_id: str
    sku: str
    topic: str
    recommendation: QualityRecommendation
    cited_return_ids: list[str] = Field(default_factory=list)
    cited_case_ids: list[str] = Field(default_factory=list)
    owner: str | None = None
    reason: str
    status: Literal["ok", "uncertain", "incomplete"] = "ok"


EvidenceBrief.model_rebuild()
