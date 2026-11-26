from __future__ import annotations

import json
import logging
from typing import Any
from uuid import uuid4

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import AgentCard, Message, Part, Role, TextPart

from retail_review.a2a.quality_server import QUALITY_SKILL_ID
from retail_review.models import (
    QualityInvestigationResult,
    QualityRecommendation,
    QualityReferral,
)

logger = logging.getLogger(__name__)


class A2AHandoffError(Exception):
    def __init__(self, message: str, *, incomplete: bool = False) -> None:
        super().__init__(message)
        self.incomplete = incomplete


def _extract_text(event: Any) -> str:
    if isinstance(event, Message):
        chunks: list[str] = []
        for part in event.parts or []:
            root = getattr(part, "root", part)
            text = getattr(root, "text", None)
            if text:
                chunks.append(text)
        return "\n".join(chunks)

    if isinstance(event, tuple) and len(event) == 2:
        task, _update = event
        artifacts = getattr(task, "artifacts", None) or []
        chunks = []
        for artifact in artifacts:
            for part in getattr(artifact, "parts", []) or []:
                root = getattr(part, "root", part)
                text = getattr(root, "text", None)
                if text:
                    chunks.append(text)
        if chunks:
            return "\n".join(chunks)
        status = getattr(task, "status", None)
        message = getattr(status, "message", None) if status else None
        if message:
            return _extract_text(message)

    return str(event)


async def discover_agent_card(
    *,
    endpoint: str,
    timeout_seconds: float,
    headers: dict[str, str] | None = None,
) -> AgentCard:
    async with httpx.AsyncClient(timeout=timeout_seconds, headers=headers or {}) as client:
        resolver = A2ACardResolver(httpx_client=client, base_url=endpoint.rstrip("/") + "/")
        return await resolver.get_agent_card()


def ensure_quality_skill(card: AgentCard) -> Any:
    skills = card.skills or []
    for skill in skills:
        if skill.id == QUALITY_SKILL_ID:
            return skill
    raise A2AHandoffError(
        f"Trusted endpoint Agent Card is missing skill '{QUALITY_SKILL_ID}'."
    )


async def delegate_quality_investigation(
    *,
    endpoint: str,
    timeout_seconds: float,
    payload: dict[str, Any],
    correlation_id: str,
    headers: dict[str, str] | None = None,
) -> QualityReferral:
    """One logical A2A delegation across a real HTTP boundary."""
    request_headers = {
        "X-Correlation-Id": correlation_id,
        **(headers or {}),
    }
    try:
        async with httpx.AsyncClient(
            timeout=timeout_seconds, headers=request_headers
        ) as httpx_client:
            resolver = A2ACardResolver(
                httpx_client=httpx_client,
                base_url=endpoint.rstrip("/") + "/",
            )
            agent_card = await resolver.get_agent_card()
            ensure_quality_skill(agent_card)

            config = ClientConfig(httpx_client=httpx_client, streaming=False)
            client = ClientFactory(config).create(agent_card)
            message = Message(
                kind="message",
                role=Role.user,
                message_id=uuid4().hex,
                parts=[Part(root=TextPart(text=json.dumps(payload)))],
                metadata={"correlation_id": correlation_id},
            )

            event = None
            async for item in client.send_message(message):
                event = item
                break

            if event is None:
                raise A2AHandoffError("Specialist returned no A2A event.", incomplete=True)

            text = _extract_text(event)
            parsed = json.loads(text)
            result = QualityInvestigationResult.model_validate(parsed)

            # Reject cross-SKU evidence from specialist.
            if result.sku and result.sku != payload["sku"]:
                return QualityReferral(
                    requested=True,
                    endpoint=endpoint,
                    skill_id=QUALITY_SKILL_ID,
                    recommendation=QualityRecommendation.INCOMPLETE,
                    reason=(
                        f"Rejected specialist evidence for a different SKU ({result.sku})."
                    ),
                    specialist_status="incomplete",
                    raw_response_preview=text[:500],
                )

            status = result.status
            recommendation = result.recommendation
            if status == "incomplete":
                recommendation = QualityRecommendation.INCOMPLETE

            return QualityReferral(
                requested=True,
                endpoint=endpoint,
                skill_id=QUALITY_SKILL_ID,
                recommendation=recommendation,
                cited_return_ids=result.cited_return_ids,
                cited_case_ids=result.cited_case_ids,
                owner=result.owner,
                reason=result.reason,
                specialist_status=status,
                raw_response_preview=text[:500],
            )
    except httpx.TimeoutException as exc:
        logger.warning(
            "quality A2A timeout",
            extra={"correlation_id": correlation_id},
        )
        return QualityReferral(
            requested=True,
            endpoint=endpoint,
            skill_id=QUALITY_SKILL_ID,
            recommendation=QualityRecommendation.INCOMPLETE,
            reason=f"Specialist timed out after {timeout_seconds}s: {exc}",
            specialist_status="incomplete",
        )
    except A2AHandoffError as exc:
        return QualityReferral(
            requested=True,
            endpoint=endpoint,
            skill_id=QUALITY_SKILL_ID,
            recommendation=QualityRecommendation.INCOMPLETE,
            reason=str(exc),
            specialist_status="incomplete",
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "quality A2A handoff failed",
            extra={"correlation_id": correlation_id},
        )
        return QualityReferral(
            requested=True,
            endpoint=endpoint,
            skill_id=QUALITY_SKILL_ID,
            recommendation=QualityRecommendation.INCOMPLETE,
            reason=f"Specialist handoff failed: {exc}",
            specialist_status="incomplete",
        )
