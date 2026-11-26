from __future__ import annotations

from retail_review.models import QualityInvestigationResult, QualityRecommendation
from retail_review.tools.quality_tools import find_matching_returns, find_open_qa_case


def investigate_quality(
    *,
    sku: str,
    topic: str,
    baseline_week: str,
    current_week: str,
    measured_baseline_rate: float | None,
    measured_current_rate: float | None,
    review_ids: list[str],
    correlation_id: str,
) -> QualityInvestigationResult:
    """Deterministic Product Quality investigation over specialist fixtures only."""
    _ = (
        baseline_week,
        measured_baseline_rate,
        measured_current_rate,
        review_ids,
    )

    returns_payload = find_matching_returns(sku=sku, topic=topic, week=current_week)
    case_payload = find_open_qa_case(sku=sku, topic=topic)

    if "error" in returns_payload or "error" in case_payload:
        return QualityInvestigationResult(
            correlation_id=correlation_id,
            sku=sku,
            topic=topic,
            recommendation=QualityRecommendation.UNCERTAIN,
            reason="Quality fixtures returned a structured error; records unavailable or invalid.",
            status="uncertain",
        )

    returns = returns_payload.get("returns", [])
    return_ids = [r["return_id"] for r in returns]
    open_case = case_payload.get("case")

    if open_case and returns:
        # Guard against cross-SKU contamination in case payload.
        if open_case["sku"] != sku:
            return QualityInvestigationResult(
                correlation_id=correlation_id,
                sku=sku,
                topic=topic,
                recommendation=QualityRecommendation.UNCERTAIN,
                cited_return_ids=return_ids,
                reason="Open case SKU does not match the referred SKU; treating as uncertain.",
                status="uncertain",
            )
        return QualityInvestigationResult(
            correlation_id=correlation_id,
            sku=sku,
            topic=topic,
            recommendation=QualityRecommendation.ROUTE_EXISTING_CASE,
            cited_return_ids=return_ids,
            cited_case_ids=[open_case["case_id"]],
            owner=open_case["owner"],
            reason=(
                f"Matching returns found and open case {open_case['case_id']} "
                f"already owned by {open_case['owner']}."
            ),
            status="ok",
        )

    if returns and not open_case:
        return QualityInvestigationResult(
            correlation_id=correlation_id,
            sku=sku,
            topic=topic,
            recommendation=QualityRecommendation.OPEN_NEW_INVESTIGATION,
            cited_return_ids=return_ids,
            reason=(
                "Corroborating warehouse returns found and no open QA case exists; "
                "recommend a new human investigation. No external ticket was written."
            ),
            status="ok",
        )

    return QualityInvestigationResult(
        correlation_id=correlation_id,
        sku=sku,
        topic=topic,
        recommendation=QualityRecommendation.UNCERTAIN,
        cited_return_ids=return_ids,
        cited_case_ids=[open_case["case_id"]] if open_case else [],
        owner=open_case["owner"] if open_case else None,
        reason="Returns and QA records disagree or are insufficient to recommend action.",
        status="uncertain",
    )
