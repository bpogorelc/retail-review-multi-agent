from __future__ import annotations

import logging
import time
import uuid
from contextlib import contextmanager
from typing import Iterator


def new_correlation_id() -> str:
    return f"corr-{uuid.uuid4().hex[:12]}"


def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s corr=%(correlation_id)s %(message)s",
    )
    logging.getLogger().handlers[0].addFilter(_CorrelationFilter())


class _CorrelationFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "correlation_id"):
            record.correlation_id = "-"
        return True


@contextmanager
def tool_timer(
    logger: logging.Logger,
    *,
    correlation_id: str,
    tool_name: str,
) -> Iterator[dict[str, object]]:
    started = time.perf_counter()
    ctx: dict[str, object] = {"outcome": "ok"}
    try:
        yield ctx
    except Exception:
        ctx["outcome"] = "error"
        raise
    finally:
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "tool=%s outcome=%s latency_ms=%s",
            tool_name,
            ctx.get("outcome", "ok"),
            latency_ms,
            extra={"correlation_id": correlation_id},
        )
