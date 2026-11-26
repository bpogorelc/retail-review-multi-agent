from __future__ import annotations

from typing import Any

from retail_review.data import load_qa_cases, load_returns
from retail_review.models import ToolError

# Fixture-level mapping from review topics to warehouse reason codes.
TOPIC_REASON_CODES: dict[str, set[str]] = {
    "sole_separation": {"SOLE_SEPARATION"},
    "strap_break": {"STRAP_FAILURE"},
    "adhesive_failure": {"ADHESIVE_FAILURE"},
    "shrinkage": {"SHRINKAGE"},
}


def _error(code: str, message: str, **details: Any) -> dict[str, Any]:
    return ToolError(error=message, code=code, details=details).model_dump()


def find_matching_returns(sku: str, topic: str, week: str | None = None) -> dict[str, Any]:
    """Read-only lookup of synthetic warehouse returns for a SKU/topic."""
    if not isinstance(sku, str) or not sku.strip():
        return _error("invalid_argument", "sku must be a non-empty string")
    if not isinstance(topic, str) or not topic.strip():
        return _error("invalid_argument", "topic must be a non-empty string")

    reason_codes = TOPIC_REASON_CODES.get(topic, set())
    matches = []
    for row in load_returns():
        if row["sku"] != sku:
            continue
        if week is not None and row["week"] != week:
            continue
        if row["reason_code"] not in reason_codes:
            continue
        matches.append(
            {
                "return_id": row["return_id"],
                "sku": row["sku"],
                "week": row["week"],
                "reason_code": row["reason_code"],
                "reason_text": row["reason_text"],
            }
        )
    return {"sku": sku, "topic": topic, "week": week, "count": len(matches), "returns": matches}


def find_open_qa_case(sku: str, topic: str) -> dict[str, Any]:
    """Read-only lookup of an open synthetic QA case for a SKU/topic."""
    if not isinstance(sku, str) or not sku.strip():
        return _error("invalid_argument", "sku must be a non-empty string")
    if not isinstance(topic, str) or not topic.strip():
        return _error("invalid_argument", "topic must be a non-empty string")

    for row in load_qa_cases():
        if row["sku"] == sku and row["topic"] == topic and row["status"] == "open":
            return {
                "found": True,
                "case": {
                    "case_id": row["case_id"],
                    "sku": row["sku"],
                    "topic": row["topic"],
                    "status": row["status"],
                    "owner": row["owner"],
                    "summary": row["summary"],
                },
            }
    return {"found": False, "case": None}
