from __future__ import annotations

from retail_review.config import Settings, load_settings
from retail_review.models import Decision, PeriodStats, RateComparison


def topic_rate(mentions: int, total: int) -> float | None:
    """Return unrounded rate, or null when the denominator is zero."""
    if total == 0:
        return None
    return mentions / total


def percentage_point_change(baseline_rate: float | None, current_rate: float | None) -> float | None:
    if baseline_rate is None or current_rate is None:
        return None
    return (current_rate - baseline_rate) * 100.0


def decide(
    *,
    baseline_total: int,
    current_total: int,
    baseline_rate: float | None,
    current_rate: float | None,
    settings: Settings | None = None,
) -> tuple[Decision, str]:
    cfg = settings or load_settings()
    if baseline_total < cfg.min_reviews_per_period or current_total < cfg.min_reviews_per_period:
        return (
            Decision.INSUFFICIENT_EVIDENCE,
            (
                "Illustrative policy: if either period has fewer than "
                f"{cfg.min_reviews_per_period} reviews, report insufficient evidence."
            ),
        )

    pp = percentage_point_change(baseline_rate, current_rate)
    if pp is None:
        return Decision.INSUFFICIENT_EVIDENCE, "Rate unavailable for at least one period."

    if pp >= cfg.rise_threshold_pp:
        return (
            Decision.FLAG_FOR_REVIEW,
            (
                "Illustrative policy: flag a rise of at least "
                f"{cfg.rise_threshold_pp:g} percentage points for review "
                f"(observed {pp:.6f} pp, unrounded)."
            ),
        )

    return (
        Decision.NO_MATERIAL_RISE,
        (
            "Complaint incidence did not rise by the illustrative "
            f"{cfg.rise_threshold_pp:g} percentage-point threshold "
            f"(observed {pp:.6f} pp)."
        ),
    )


def build_comparison(
    *,
    sku: str,
    topic: str,
    baseline: PeriodStats,
    current: PeriodStats,
    settings: Settings | None = None,
) -> RateComparison:
    pp = percentage_point_change(baseline.rate, current.rate)
    decision, rationale = decide(
        baseline_total=baseline.total_reviews,
        current_total=current.total_reviews,
        baseline_rate=baseline.rate,
        current_rate=current.rate,
        settings=settings,
    )
    return RateComparison(
        sku=sku,
        topic=topic,
        baseline=baseline,
        current=current,
        percentage_point_change=pp,
        decision=decision,
        rationale=rationale,
    )
