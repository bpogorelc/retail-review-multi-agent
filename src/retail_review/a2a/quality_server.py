from __future__ import annotations

import json
import logging
import os
from typing import Any

import uvicorn
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.apps import A2AStarletteApplication
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentSkill,
    Part,
    TextPart,
    UnsupportedOperationError,
)
from a2a.utils import new_task
from a2a.utils.errors import ServerError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from retail_review.quality_logic import investigate_quality

logger = logging.getLogger(__name__)

QUALITY_SKILL_ID = "quality-investigation"


def build_agent_card(*, url: str, offline_double: bool = True) -> AgentCard:
    description = (
        "Product Quality specialist. Owns warehouse return reasons and QA case "
        "lookups for referred SKU/topic investigations."
    )
    if offline_double:
        description += " Offline mode: deterministic model double behind A2A."

    return AgentCard(
        name="product-quality-specialist",
        description=description,
        url=url,
        version="0.1.0",
        protocol_version="0.3.0",
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["text"],
        default_output_modes=["text", "application/json"],
        skills=[
            AgentSkill(
                id=QUALITY_SKILL_ID,
                name="Quality investigation",
                description=(
                    "Given SKU, topic, periods, measured rates, review IDs and a "
                    "correlation ID, check matching returns and open QA cases. "
                    "Recommend routing to an existing owner or a new human investigation. "
                    "Never writes external tickets."
                ),
                tags=["quality", "returns", "qa", "a2a"],
                examples=[
                    json.dumps(
                        {
                            "sku": "TrailStep-BOOT-001",
                            "topic": "sole_separation",
                            "baseline_week": "2024-W40",
                            "current_week": "2024-W41",
                            "correlation_id": "corr-demo",
                        }
                    )
                ],
            )
        ],
        preferred_transport="JSONRPC",
    )


def _parse_payload(text: str) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise ValueError("empty specialist request")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("specialist request must be JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("specialist request must be a JSON object")
    return payload


class DeterministicQualityExecutor(AgentExecutor):
    """Deterministic Product Quality double served over real A2A HTTP."""

    def __init__(self, *, force_timeout: bool = False) -> None:
        self.force_timeout = force_timeout
        self.call_count = 0

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        self.call_count += 1
        task = context.current_task or new_task(context.message)
        if not context.current_task:
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)

        if self.force_timeout:
            result = {
                "correlation_id": "unknown",
                "sku": "",
                "topic": "",
                "recommendation": "incomplete",
                "cited_return_ids": [],
                "cited_case_ids": [],
                "owner": None,
                "reason": "Simulated specialist timeout.",
                "status": "incomplete",
            }
            await updater.add_artifact(
                [Part(root=TextPart(text=json.dumps(result)))]
            )
            await updater.complete()
            return

        try:
            payload = _parse_payload(context.get_user_input())
            result = investigate_quality(
                sku=str(payload["sku"]),
                topic=str(payload["topic"]),
                baseline_week=str(payload.get("baseline_week", "")),
                current_week=str(payload.get("current_week", "")),
                measured_baseline_rate=payload.get("measured_baseline_rate"),
                measured_current_rate=payload.get("measured_current_rate"),
                review_ids=list(payload.get("review_ids") or []),
                correlation_id=str(payload.get("correlation_id", "unknown")),
            ).model_dump(mode="json")
        except Exception as exc:  # noqa: BLE001 - return structured uncertainty
            logger.exception("quality investigation failed")
            result = {
                "correlation_id": "unknown",
                "sku": "",
                "topic": "",
                "recommendation": "uncertain",
                "cited_return_ids": [],
                "cited_case_ids": [],
                "owner": None,
                "reason": f"Specialist could not complete investigation: {exc}",
                "status": "uncertain",
            }

        await updater.add_artifact([Part(root=TextPart(text=json.dumps(result)))])
        await updater.complete()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise ServerError(error=UnsupportedOperationError())


def create_app(
    *,
    host: str = "127.0.0.1",
    port: int = 9000,
    offline_double: bool = True,
    force_timeout: bool = False,
    executor: DeterministicQualityExecutor | None = None,
) -> tuple[Starlette, DeterministicQualityExecutor]:
    url = os.getenv("AGENTCORE_RUNTIME_URL") or f"http://{host}:{port}/"
    card = build_agent_card(url=url, offline_double=offline_double)
    quality_executor = executor or DeterministicQualityExecutor(force_timeout=force_timeout)
    handler = DefaultRequestHandler(
        agent_executor=quality_executor,
        task_store=InMemoryTaskStore(),
    )
    a2a_app = A2AStarletteApplication(agent_card=card, http_handler=handler).build()

    async def ping(_request: Request) -> JSONResponse:
        return JSONResponse({"status": "Healthy"})

    # Mount A2A routes and an AgentCore-compatible health endpoint.
    app = Starlette(
        routes=[
            Route("/ping", ping, methods=["GET"]),
            *a2a_app.routes,
        ]
    )
    app.state.quality_executor = quality_executor
    app.state.agent_card = card
    return app, quality_executor


def serve(
    *,
    host: str = "127.0.0.1",
    port: int = 9000,
    offline_double: bool = True,
    force_timeout: bool = False,
) -> None:
    app, _ = create_app(
        host=host,
        port=port,
        offline_double=offline_double,
        force_timeout=force_timeout,
    )
    uvicorn.run(app, host=host, port=port, log_level="info")


def serve_with_agentcore() -> None:
    """Opt-in AgentCore Runtime entrypoint (requires bedrock-agentcore extra)."""
    try:
        from bedrock_agentcore.runtime import serve_a2a
    except ImportError as exc:  # pragma: no cover
        raise SystemExit(
            "Install cloud extras: pip install -e \".[cloud]\" before AgentCore serve."
        ) from exc

    from strands import Agent, tool
    from strands.multiagent.a2a.executor import StrandsA2AExecutor

    from retail_review.tools.quality_tools import find_matching_returns, find_open_qa_case

    @tool
    def matching_returns(sku: str, topic: str, week: str | None = None) -> dict:
        """Find matching warehouse returns for a SKU and topic."""
        return find_matching_returns(sku=sku, topic=topic, week=week)

    @tool
    def open_qa_case(sku: str, topic: str) -> dict:
        """Find an open QA case for a SKU and topic."""
        return find_open_qa_case(sku=sku, topic=topic)

    def create_agent(_context_id: str) -> Agent:
        return Agent(
            name="product-quality-specialist",
            description="Product Quality specialist for returns and QA cases.",
            system_prompt=(
                "You are the Product Quality specialist. Use only your tools. "
                "Return JSON with recommendation, cited_return_ids, cited_case_ids, "
                "owner, reason, status. Never write tickets. Do not invent IDs."
            ),
            tools=[matching_returns, open_qa_case],
        )

    card = build_agent_card(
        url=os.getenv("AGENTCORE_RUNTIME_URL", "http://0.0.0.0:9000/"),
        offline_double=False,
    )
    serve_a2a(StrandsA2AExecutor(agent_factory=create_agent), card)
