from __future__ import annotations

import asyncio

from retail_review.agents.brief import build_brief
from retail_review.agents.review_agent import run_offline_investigation
from retail_review.config import Settings
from retail_review.models import Decision


def test_simulated_failed_compare_tool():
    def boom(*_args, **_kwargs):
        return {
            "error": "simulated compare failure",
            "code": "simulated_failure",
            "details": {},
        }

    settings = Settings(a2a_endpoint="http://127.0.0.1:9/")
    brief = asyncio.run(
        run_offline_investigation(
            sku="TrailStep-BOOT-001",
            topic="sole_separation",
            baseline_week="2024-W40",
            current_week="2024-W41",
            settings=settings,
            compare_fn=boom,
        )
    )
    assert brief.status == "evidence_unavailable"
    assert brief.decision == Decision.INSUFFICIENT_EVIDENCE
    assert brief.quality_referral is None
    assert "simulated compare failure" in brief.caveats[0]


def test_build_brief_rejects_cross_sku_ids():
    comparison = {
        "sku": "TrailStep-BOOT-001",
        "topic": "sole_separation",
        "baseline": {
            "week": "2024-W40",
            "total_reviews": 20,
            "topic_mentions": 1,
            "rate": 0.05,
            "review_ids": ["REV-TS-W40-01"],
        },
        "current": {
            "week": "2024-W41",
            "total_reviews": 20,
            "topic_mentions": 6,
            "rate": 0.3,
            "review_ids": ["REV-TS-W41-01"],
        },
        "percentage_point_change": 25.0,
        "decision": "flag_for_review",
        "rationale": "test",
    }
    supporting = {
        "reviews": [
            {
                "review_id": "REV-TS-W41-01",
                "sku": "TrailStep-BOOT-001",
                "week": "2024-W41",
                "topic": "sole_separation",
                "text": "ok",
            },
            {
                "review_id": "REV-PT-W41-01",
                "sku": "PromoTee-TEE-002",
                "week": "2024-W41",
                "topic": "shrinkage",
                "text": "wrong sku",
            },
        ]
    }
    brief = build_brief(
        correlation_id="corr-test",
        mode="offline",
        sku="TrailStep-BOOT-001",
        topic="sole_separation",
        baseline_week="2024-W40",
        current_week="2024-W41",
        comparison=comparison,
        supporting=supporting,
        tools_used=["compare_topic_rate", "get_supporting_reviews"],
    )
    assert brief.evidence_review_ids == ["REV-TS-W41-01"]
    assert any("Rejected" in c for c in brief.caveats)
