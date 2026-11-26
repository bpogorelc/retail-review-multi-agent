"""Opt-in Amazon Bedrock AgentCore Runtime entrypoint for the specialist only."""

from __future__ import annotations


def main() -> None:
    from retail_review.a2a.quality_server import serve_with_agentcore

    serve_with_agentcore()


if __name__ == "__main__":
    main()
