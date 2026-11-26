from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import threading
import time
from dataclasses import replace
from typing import Sequence

import uvicorn

from retail_review.a2a.quality_server import create_app, serve
from retail_review.agents.brief import format_brief_for_cli
from retail_review.agents.review_agent import (
    brief_to_json,
    run_live_investigation,
    run_offline_investigation,
)
from retail_review.config import load_settings
from retail_review.logging_util import configure_logging, new_correlation_id


def _start_local_specialist(
    *,
    host: str,
    port: int,
    force_timeout: bool = False,
) -> tuple[uvicorn.Server, threading.Thread]:
    app, _ = create_app(host=host, port=port, offline_double=True, force_timeout=force_timeout)
    config = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    # Wait briefly for bind.
    deadline = time.time() + 5
    while time.time() < deadline:
        if server.started:
            break
        time.sleep(0.05)
    return server, thread


def cmd_serve_quality(args: argparse.Namespace) -> int:
    serve(
        host=args.host,
        port=args.port,
        offline_double=not args.live_card,
        force_timeout=args.force_timeout,
    )
    return 0


def cmd_investigate(args: argparse.Namespace) -> int:
    configure_logging(logging.INFO)
    settings = load_settings()
    if args.endpoint:
        settings = replace(settings, a2a_endpoint=args.endpoint)
    if args.timeout is not None:
        settings = replace(settings, a2a_timeout_seconds=args.timeout)

    corr = args.correlation_id or new_correlation_id()
    managed_server = None
    headers = None

    if args.mode == "offline" and args.managed_specialist:
        host = "127.0.0.1"
        port = args.specialist_port
        managed_server, _thread = _start_local_specialist(
            host=host,
            port=port,
            force_timeout=args.force_timeout,
        )
        settings = replace(settings, a2a_endpoint=f"http://{host}:{port}/")

    if settings.agentcore_runtime_url and args.mode == "live":
        # Authenticated AgentCore discovery/invocation when configured.
        settings = replace(settings, a2a_endpoint=settings.agentcore_runtime_url)
        headers = {}
        if settings.bearer_token:
            headers["Authorization"] = f"Bearer {settings.bearer_token}"
        headers["X-Amzn-Bedrock-AgentCore-Runtime-Session-Id"] = corr

    try:
        if args.mode == "offline":
            brief = asyncio.run(
                run_offline_investigation(
                    sku=args.sku,
                    topic=args.topic,
                    baseline_week=args.baseline_week,
                    current_week=args.current_week,
                    correlation_id=corr,
                    settings=settings,
                    headers=headers,
                )
            )
        else:
            brief = asyncio.run(
                run_live_investigation(
                    sku=args.sku,
                    topic=args.topic,
                    baseline_week=args.baseline_week,
                    current_week=args.current_week,
                    correlation_id=corr,
                    settings=settings,
                    headers=headers,
                )
            )
    finally:
        if managed_server is not None:
            managed_server.should_exit = True

    print(format_brief_for_cli(brief))
    if args.json:
        print("\n--- JSON ---")
        print(brief_to_json(brief))
    return 0 if brief.status != "evidence_unavailable" else 2


def cmd_scenarios(args: argparse.Namespace) -> int:
    """Run the three demo SKUs offline with a managed local specialist."""
    configure_logging(logging.INFO)
    scenarios = [
        ("TrailStep-BOOT-001", "sole_separation", "rise + existing QA-017"),
        ("PromoTee-TEE-002", "shrinkage", "volume-only / flat"),
        ("MiniClip-CLIP-003", "adhesive_failure", "low-volume"),
        ("RidgeGrip-SOLE-004", "strap_break", "rise + new investigation"),
    ]
    host = "127.0.0.1"
    port = args.specialist_port
    managed_server, _thread = _start_local_specialist(host=host, port=port)
    settings = replace(load_settings(), a2a_endpoint=f"http://{host}:{port}/")
    try:
        for sku, topic, label in scenarios:
            print("=" * 72)
            print(f"SCENARIO: {label}")
            brief = asyncio.run(
                run_offline_investigation(
                    sku=sku,
                    topic=topic,
                    baseline_week="2024-W40",
                    current_week="2024-W41",
                    settings=settings,
                )
            )
            print(format_brief_for_cli(brief))
            print()
    finally:
        managed_server.should_exit = True
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="retail-review",
        description="Retail review multi-agent CLI (offline doubles or live Bedrock).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    serve_p = sub.add_parser("serve-quality", help="Serve the Product Quality A2A specialist")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=int(os.getenv("A2A_PORT", "9000")))
    serve_p.add_argument(
        "--live-card",
        action="store_true",
        help="Omit the offline-double label from the Agent Card description",
    )
    serve_p.add_argument(
        "--force-timeout",
        action="store_true",
        help="Force incomplete specialist responses (test aid)",
    )
    serve_p.set_defaults(func=cmd_serve_quality)

    inv = sub.add_parser("investigate", help="Run the sales-facing review investigation")
    inv.add_argument("--sku", required=True)
    inv.add_argument("--topic", required=True)
    inv.add_argument("--baseline-week", default="2024-W40")
    inv.add_argument("--current-week", default="2024-W41")
    inv.add_argument("--mode", choices=["offline", "live"], default="offline")
    inv.add_argument("--endpoint", help="Trusted A2A endpoint override")
    inv.add_argument("--timeout", type=float, help="A2A timeout seconds")
    inv.add_argument("--correlation-id")
    inv.add_argument("--json", action="store_true")
    inv.add_argument(
        "--managed-specialist",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="In offline mode, start a local specialist automatically (default: true)",
    )
    inv.add_argument("--specialist-port", type=int, default=9000)
    inv.add_argument("--force-timeout", action="store_true")
    inv.set_defaults(func=cmd_investigate)

    sc = sub.add_parser("scenarios", help="Run the canned offline demo scenarios")
    sc.add_argument("--specialist-port", type=int, default=9000)
    sc.set_defaults(func=cmd_scenarios)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
