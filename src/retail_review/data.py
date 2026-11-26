from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _load_json(name: str) -> dict[str, Any]:
    path = FIXTURES_DIR / name
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache(maxsize=1)
def load_reviews() -> list[dict[str, Any]]:
    payload = _load_json("reviews.json")
    return list(payload["reviews"])


@lru_cache(maxsize=1)
def load_returns() -> list[dict[str, Any]]:
    payload = _load_json("warehouse_returns.json")
    return list(payload["returns"])


@lru_cache(maxsize=1)
def load_qa_cases() -> list[dict[str, Any]]:
    payload = _load_json("qa_cases.json")
    return list(payload["cases"])


def reset_caches() -> None:
    load_reviews.cache_clear()
    load_returns.cache_clear()
    load_qa_cases.cache_clear()
