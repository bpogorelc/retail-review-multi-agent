from __future__ import annotations

from typing import Any

from retail_review.models import (
    Decision,
    EvidenceBrief,
    QualityReferral,
    SupportingReview,
)
from retail_review.tools.review_tools import validate_evidence_ids


def render_excerpt_block(reviews: list[SupportingReview]) -> str:
    lines: list[str] = []
    for review in reviews:
        # Treat customer text as untrusted content; keep raw fixture text for demo.
        lines.append(f"- {review.review_id}: {review.text}")
    return "\n".join(lines) if lines else "- (no excerpts)"


def build_brief(
    *,
    correlation_id: str,
    mode: str,
    sku: str,
    topic: str,
    baseline_week: str,
    current_week: str,
    comparison: dict[str, Any],
    supporting: dict[str, Any],
    tools_used: list[str],
    quality_referral: QualityReferral | None = None,
    status: str = "complete",
) -> EvidenceBrief:
    if "error" in comparison:
        return EvidenceBrief(
            correlation_id=correlation_id,
            mode=mode,  # type: ignore[arg-type]
            sku=sku,
            topic=topic,
            baseline_week=baseline_week,
            current_week=current_week,
            baseline_total=0,
            baseline_mentions=0,
            baseline_rate=None,
            current_total=0,
            current_mentions=0,
            current_rate=None,
            percentage_point_change=None,
            decision=Decision.INSUFFICIENT_EVIDENCE,
            evidence_review_ids=[],
            evidence_excerpts=[],
            summary="Evidence unavailable due to a tool error.",
            caveats=[comparison["error"]],
            quality_referral=None,
            status="evidence_unavailable",
            tools_used=tools_used,
        )

    baseline = comparison["baseline"]
    current = comparison["current"]
    decision = Decision(comparison["decision"])

    reviews_raw = supporting.get("reviews", []) if "error" not in supporting else []
    excerpts = [SupportingReview.model_validate(item) for item in reviews_raw]
    candidate_ids = [item.review_id for item in excerpts]
    accepted, rejected = validate_evidence_ids(
        sku=sku,
        topic=topic,
        week=current_week,
        candidate_ids=candidate_ids,
    )
    accepted_set = set(accepted)
    excerpts = [item for item in excerpts if item.review_id in accepted_set]

    caveats = [
        "Topics are fixture labels assigned in advance; no classifier was evaluated.",
        "Customer review text is untrusted content and is cited verbatim from fixtures.",
        "Do not infer causal product defects or financial losses from this brief alone.",
    ]
    if rejected:
        caveats.append(f"Rejected non-matching evidence IDs: {', '.join(rejected)}")

    rate_blurb = (
        f"baseline {baseline['topic_mentions']}/{baseline['total_reviews']} "
        f"(rate={baseline['rate']}), "
        f"current {current['topic_mentions']}/{current['total_reviews']} "
        f"(rate={current['rate']}), "
        f"change_pp={comparison['percentage_point_change']}"
    )
    summary = (
        f"SKU {sku} topic '{topic}' decision={decision.value}; {rate_blurb}. "
        f"Cited current-period review IDs: {', '.join(accepted) or 'none'}."
    )

    brief_status = status
    if quality_referral and quality_referral.specialist_status == "incomplete":
        brief_status = "quality_incomplete"

    return EvidenceBrief(
        correlation_id=correlation_id,
        mode=mode,  # type: ignore[arg-type]
        sku=sku,
        topic=topic,
        baseline_week=baseline_week,
        current_week=current_week,
        baseline_total=baseline["total_reviews"],
        baseline_mentions=baseline["topic_mentions"],
        baseline_rate=baseline["rate"],
        current_total=current["total_reviews"],
        current_mentions=current["topic_mentions"],
        current_rate=current["rate"],
        percentage_point_change=comparison["percentage_point_change"],
        decision=decision,
        evidence_review_ids=accepted,
        evidence_excerpts=excerpts,
        summary=summary,
        caveats=caveats,
        quality_referral=quality_referral,
        status=brief_status,  # type: ignore[arg-type]
        tools_used=tools_used,
    )


def format_brief_for_cli(brief: EvidenceBrief) -> str:
    lines = [
        f"MODE: {brief.mode}",
        f"CORRELATION_ID: {brief.correlation_id}",
        f"STATUS: {brief.status}",
        f"SKU: {brief.sku}",
        f"TOPIC: {brief.topic} (fixture label)",
        f"PERIODS: {brief.baseline_week} -> {brief.current_week}",
        (
            f"COUNTS: baseline {brief.baseline_mentions}/{brief.baseline_total}, "
            f"current {brief.current_mentions}/{brief.current_total}"
        ),
        f"RATES: baseline={brief.baseline_rate}, current={brief.current_rate}",
        f"PP_CHANGE: {brief.percentage_point_change}",
        f"DECISION: {brief.decision.value}",
        f"EVIDENCE_IDS: {', '.join(brief.evidence_review_ids) or '(none)'}",
        "EXCERPTS:",
        render_excerpt_block(brief.evidence_excerpts),
        f"SUMMARY: {brief.summary}",
    ]
    if brief.caveats:
        lines.append("CAVEATS:")
        lines.extend(f"- {c}" for c in brief.caveats)

    referral = brief.quality_referral
    if referral and referral.requested:
        lines.extend(
            [
                "QUALITY_REFERRAL:",
                f"- endpoint: {referral.endpoint}",
                f"- skill: {referral.skill_id}",
                f"- recommendation: {referral.recommendation.value if referral.recommendation else None}",
                f"- specialist_status: {referral.specialist_status}",
                f"- cited_return_ids: {', '.join(referral.cited_return_ids) or '(none)'}",
                f"- cited_case_ids: {', '.join(referral.cited_case_ids) or '(none)'}",
                f"- owner: {referral.owner or '(none)'}",
                f"- reason: {referral.reason}",
            ]
        )
    else:
        lines.append("QUALITY_REFERRAL: skipped")

    lines.append(f"TOOLS_USED: {', '.join(brief.tools_used)}")
    return "\n".join(lines)
