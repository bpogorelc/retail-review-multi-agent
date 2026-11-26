"""Opt-in live AgentCore smoke test.

Skipped unless AGENTCORE_RUNTIME_URL and BEARER_TOKEN are set.
This file does not invent deployment success; it only runs when credentials exist.
"""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.cloud


@pytest.mark.asyncio
async def test_agentcore_quality_card_and_handoff():
    runtime_url = os.getenv("AGENTCORE_RUNTIME_URL")
    bearer = os.getenv("BEARER_TOKEN")
    if not runtime_url or not bearer:
        pytest.skip("Cloud smoke requires AGENTCORE_RUNTIME_URL and BEARER_TOKEN")

    from uuid import uuid4

    from retail_review.a2a.client import delegate_quality_investigation, discover_agent_card
    from retail_review.a2a.quality_server import QUALITY_SKILL_ID

    corr = f"corr-cloud-{uuid4().hex[:8]}"
    headers = {
        "Authorization": f"Bearer {bearer}",
        "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id": corr,
    }
    card = await discover_agent_card(
        endpoint=runtime_url,
        timeout_seconds=float(os.getenv("A2A_TIMEOUT_SECONDS", "60")),
        headers=headers,
    )
    assert any(skill.id == QUALITY_SKILL_ID for skill in (card.skills or []))

    referral = await delegate_quality_investigation(
        endpoint=runtime_url,
        timeout_seconds=float(os.getenv("A2A_TIMEOUT_SECONDS", "60")),
        payload={
            "sku": "TrailStep-BOOT-001",
            "topic": "sole_separation",
            "baseline_week": "2024-W40",
            "current_week": "2024-W41",
            "measured_baseline_rate": 0.05,
            "measured_current_rate": 0.30,
            "review_ids": ["REV-TS-W41-01"],
            "correlation_id": corr,
        },
        correlation_id=corr,
        headers=headers,
    )
    assert referral.requested is True
    assert referral.specialist_status in {"ok", "uncertain", "incomplete"}
    if referral.specialist_status == "ok":
        assert referral.cited_return_ids or referral.cited_case_ids
