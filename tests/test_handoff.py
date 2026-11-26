from __future__ import annotations

import asyncio
import json
import socket
import threading
import time

import pytest
import uvicorn
from a2a.server.tasks import TaskUpdater
from a2a.types import Part, TextPart
from a2a.utils import new_task

from retail_review.a2a.client import delegate_quality_investigation
from retail_review.a2a.quality_server import DeterministicQualityExecutor, create_app
from retail_review.agents.review_agent import run_offline_investigation
from retail_review.config import Settings
from retail_review.models import Decision, QualityRecommendation
from retail_review.quality_logic import investigate_quality


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _serve(executor: DeterministicQualityExecutor, port: int) -> uvicorn.Server:
    app, _ = create_app(host="127.0.0.1", port=port, executor=executor)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 5
    while time.time() < deadline and not server.started:
        time.sleep(0.05)
    assert server.started
    return server


def test_quality_logic_existing_case_and_new_case():
    existing = investigate_quality(
        sku="TrailStep-BOOT-001",
        topic="sole_separation",
        baseline_week="2024-W40",
        current_week="2024-W41",
        measured_baseline_rate=0.05,
        measured_current_rate=0.30,
        review_ids=["REV-TS-W41-01"],
        correlation_id="corr-existing",
    )
    assert existing.recommendation == QualityRecommendation.ROUTE_EXISTING_CASE
    assert existing.cited_case_ids == ["QA-017"]
    assert set(existing.cited_return_ids) == {"RET-TS-501", "RET-TS-502"}
    assert existing.owner == "qa.owner.demo"

    fresh = investigate_quality(
        sku="RidgeGrip-SOLE-004",
        topic="strap_break",
        baseline_week="2024-W40",
        current_week="2024-W41",
        measured_baseline_rate=0.05,
        measured_current_rate=0.30,
        review_ids=["REV-RG-W41-01"],
        correlation_id="corr-new",
    )
    assert fresh.recommendation == QualityRecommendation.OPEN_NEW_INVESTIGATION
    assert fresh.cited_case_ids == []
    assert set(fresh.cited_return_ids) == {"RET-RG-701", "RET-RG-702"}


def test_handoff_once_for_qualifying_zero_for_flat_and_low():
    port = _free_port()
    executor = DeterministicQualityExecutor()
    server = _serve(executor, port)
    settings = Settings(a2a_endpoint=f"http://127.0.0.1:{port}/", a2a_timeout_seconds=10)
    try:
        rise = asyncio.run(
            run_offline_investigation(
                sku="TrailStep-BOOT-001",
                topic="sole_separation",
                baseline_week="2024-W40",
                current_week="2024-W41",
                settings=settings,
            )
        )
        assert rise.decision == Decision.FLAG_FOR_REVIEW
        assert executor.call_count == 1
        assert rise.quality_referral is not None
        assert rise.quality_referral.requested is True
        assert rise.quality_referral.recommendation == QualityRecommendation.ROUTE_EXISTING_CASE
        assert "QA-017" in rise.quality_referral.cited_case_ids

        flat = asyncio.run(
            run_offline_investigation(
                sku="PromoTee-TEE-002",
                topic="shrinkage",
                baseline_week="2024-W40",
                current_week="2024-W41",
                settings=settings,
            )
        )
        assert flat.decision == Decision.NO_MATERIAL_RISE
        assert executor.call_count == 1
        assert flat.quality_referral is not None
        assert flat.quality_referral.requested is False

        low = asyncio.run(
            run_offline_investigation(
                sku="MiniClip-CLIP-003",
                topic="adhesive_failure",
                baseline_week="2024-W40",
                current_week="2024-W41",
                settings=settings,
            )
        )
        assert low.decision == Decision.INSUFFICIENT_EVIDENCE
        assert executor.call_count == 1
        assert low.quality_referral is not None
        assert low.quality_referral.requested is False

        new_case = asyncio.run(
            run_offline_investigation(
                sku="RidgeGrip-SOLE-004",
                topic="strap_break",
                baseline_week="2024-W40",
                current_week="2024-W41",
                settings=settings,
            )
        )
        assert new_case.decision == Decision.FLAG_FOR_REVIEW
        assert executor.call_count == 2
        assert new_case.quality_referral.recommendation == (
            QualityRecommendation.OPEN_NEW_INVESTIGATION
        )
    finally:
        server.should_exit = True


def test_timeout_marks_incomplete():
    port = _free_port()
    executor = DeterministicQualityExecutor(force_timeout=True)
    server = _serve(executor, port)
    settings = Settings(a2a_endpoint=f"http://127.0.0.1:{port}/", a2a_timeout_seconds=10)
    try:
        brief = asyncio.run(
            run_offline_investigation(
                sku="TrailStep-BOOT-001",
                topic="sole_separation",
                baseline_week="2024-W40",
                current_week="2024-W41",
                settings=settings,
            )
        )
        assert brief.decision == Decision.FLAG_FOR_REVIEW
        assert brief.status == "quality_incomplete"
        assert brief.quality_referral is not None
        assert brief.quality_referral.specialist_status == "incomplete"
        assert brief.quality_referral.recommendation == QualityRecommendation.INCOMPLETE
        assert brief.current_mentions == 6
        assert brief.evidence_review_ids
    finally:
        server.should_exit = True


def test_reject_cross_sku_specialist_evidence():
    class BadSkuExecutor(DeterministicQualityExecutor):
        async def execute(self, context, event_queue):
            self.call_count += 1
            task = context.current_task or new_task(context.message)
            if not context.current_task:
                await event_queue.enqueue_event(task)
            updater = TaskUpdater(event_queue, task.id, task.context_id)
            payload = {
                "correlation_id": "x",
                "sku": "OTHER-SKU",
                "topic": "sole_separation",
                "recommendation": "route_existing_case",
                "cited_return_ids": ["RET-TS-501"],
                "cited_case_ids": ["QA-017"],
                "owner": "qa.owner.demo",
                "reason": "mismatch",
                "status": "ok",
            }
            await updater.add_artifact([Part(root=TextPart(text=json.dumps(payload)))])
            await updater.complete()

    port = _free_port()
    server = _serve(BadSkuExecutor(), port)
    try:
        referral = asyncio.run(
            delegate_quality_investigation(
                endpoint=f"http://127.0.0.1:{port}/",
                timeout_seconds=10,
                payload={
                    "sku": "TrailStep-BOOT-001",
                    "topic": "sole_separation",
                    "baseline_week": "2024-W40",
                    "current_week": "2024-W41",
                    "review_ids": ["REV-TS-W41-01"],
                    "correlation_id": "corr-x",
                },
                correlation_id="corr-x",
            )
        )
        assert referral.specialist_status == "incomplete"
        assert "different sku" in (referral.reason or "").lower()
        assert referral.cited_return_ids == []
        assert referral.cited_case_ids == []
    finally:
        server.should_exit = True
