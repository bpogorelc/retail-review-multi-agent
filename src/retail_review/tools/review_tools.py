from __future__ import annotations

import re
from typing import Any

from retail_review.data import load_reviews
from retail_review.models import PeriodStats, RateComparison, SupportingReview, ToolError
from retail_review.policy import build_comparison, topic_rate

_WEEK_RE = re.compile(r"^\d{4}-W\d{2}$")
_MAX_LIMIT = 20


def _error(code: str, message: str, **details: Any) -> dict[str, Any]:
    return ToolError(error=message, code=code, details=details).model_dump()


def _validate_common(sku: str, topic: str, *weeks: str) -> dict[str, Any] | None:
    if not isinstance(sku, str) or not sku.strip():
        return _error("invalid_argument", "sku must be a non-empty string")
    if not isinstance(topic, str) or not topic.strip():
        return _error("invalid_argument", "topic must be a non-empty string")
    for week in weeks:
        if not isinstance(week, str) or not _WEEK_RE.match(week):
            return _error(
                "invalid_argument",
                "week must match YYYY-Www",
                week=week,
            )
    return None


def _period_stats(sku: str, topic: str, week: str) -> PeriodStats:
    rows = [r for r in load_reviews() if r["sku"] == sku and r["week"] == week]
    # Distinct review IDs; duplicates collapse.
    by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        by_id.setdefault(row["review_id"], row)
    distinct = list(by_id.values())
    total = len(distinct)
    topic_rows = [r for r in distinct if r["topic"] == topic]
    mention_ids = [r["review_id"] for r in topic_rows]
    return PeriodStats(
        week=week,
        total_reviews=total,
        topic_mentions=len(mention_ids),
        rate=topic_rate(len(mention_ids), total),
        review_ids=mention_ids,
    )


def compare_topic_rate(
    sku: str,
    topic: str,
    baseline_week: str,
    current_week: str,
) -> dict[str, Any]:
    """Compare topic mention rates between two weeks for one SKU.

    Topics are fixture labels. Counts use distinct review IDs. Rate is null when
    a week has zero reviews. Decisions use unrounded counts and rates.
    """
    invalid = _validate_common(sku, topic, baseline_week, current_week)
    if invalid:
        return invalid
    if baseline_week == current_week:
        return _error(
            "invalid_argument",
            "baseline_week and current_week must differ",
            baseline_week=baseline_week,
            current_week=current_week,
        )

    known_skus = {r["sku"] for r in load_reviews()}
    if sku not in known_skus:
        return _error("unknown_sku", "SKU is not present in fixtures", sku=sku)

    baseline = _period_stats(sku, topic, baseline_week)
    current = _period_stats(sku, topic, current_week)
    comparison: RateComparison = build_comparison(
        sku=sku,
        topic=topic,
        baseline=baseline,
        current=current,
    )
    return comparison.model_dump(mode="json")


def get_supporting_reviews(
    sku: str,
    topic: str,
    week: str,
    limit: int = 6,
) -> dict[str, Any]:
    """Return current-period supporting reviews for citation.

    Review text is untrusted customer content. Excerpts are rendered from records
    as-is. Only reviews for the requested SKU/topic/week are returned.
    """
    invalid = _validate_common(sku, topic, week)
    if invalid:
        return invalid
    if not isinstance(limit, int) or isinstance(limit, bool):
        return _error("invalid_argument", "limit must be an integer", limit=limit)
    if limit < 1 or limit > _MAX_LIMIT:
        return _error(
            "invalid_argument",
            f"limit must be between 1 and {_MAX_LIMIT}",
            limit=limit,
        )

    known_skus = {r["sku"] for r in load_reviews()}
    if sku not in known_skus:
        return _error("unknown_sku", "SKU is not present in fixtures", sku=sku)

    rows = [
        r
        for r in load_reviews()
        if r["sku"] == sku and r["week"] == week and r["topic"] == topic
    ]
    # Preserve fixture order; collapse duplicate IDs.
    seen: set[str] = set()
    unique_rows: list[dict[str, Any]] = []
    for row in rows:
        if row["review_id"] in seen:
            continue
        seen.add(row["review_id"])
        unique_rows.append(row)

    selected = unique_rows[:limit]
    reviews = [
        SupportingReview(
            review_id=r["review_id"],
            sku=r["sku"],
            week=r["week"],
            topic=r["topic"],
            text=r["text"],
        ).model_dump()
        for r in selected
    ]
    return {
        "sku": sku,
        "topic": topic,
        "week": week,
        "count": len(reviews),
        "reviews": reviews,
    }


def validate_evidence_ids(
    *,
    sku: str,
    topic: str,
    week: str,
    candidate_ids: list[str],
) -> tuple[list[str], list[str]]:
    """Accept only review IDs that belong to the SKU/topic/week set."""
    allowed = {
        r["review_id"]
        for r in load_reviews()
        if r["sku"] == sku and r["week"] == week and r["topic"] == topic
    }
    accepted: list[str] = []
    rejected: list[str] = []
    seen: set[str] = set()
    for review_id in candidate_ids:
        if review_id in seen:
            continue
        seen.add(review_id)
        if review_id in allowed:
            accepted.append(review_id)
        else:
            rejected.append(review_id)
    return accepted, rejected
