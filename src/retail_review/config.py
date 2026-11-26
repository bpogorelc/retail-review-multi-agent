from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    aws_region: str = "us-west-2"
    bedrock_model_id: str = "us.anthropic.claude-sonnet-4-20250514"
    a2a_endpoint: str = "http://127.0.0.1:9000/"
    a2a_timeout_seconds: float = 30.0
    max_tool_calls: int = 8
    min_reviews_per_period: int = 10
    rise_threshold_pp: float = 15.0
    supporting_review_limit: int = 6
    agentcore_runtime_url: str | None = None
    bearer_token: str | None = None
    agent_arn: str | None = None


def load_settings() -> Settings:
    return Settings(
        aws_region=os.getenv("AWS_REGION", "us-west-2"),
        bedrock_model_id=os.getenv(
            "BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-20250514"
        ),
        a2a_endpoint=os.getenv("A2A_ENDPOINT", "http://127.0.0.1:9000/"),
        a2a_timeout_seconds=float(os.getenv("A2A_TIMEOUT_SECONDS", "30")),
        max_tool_calls=int(os.getenv("MAX_TOOL_CALLS", "8")),
        agentcore_runtime_url=os.getenv("AGENTCORE_RUNTIME_URL") or None,
        bearer_token=os.getenv("BEARER_TOKEN") or None,
        agent_arn=os.getenv("AGENT_ARN") or None,
    )
