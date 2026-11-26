from __future__ import annotations

import json
from pathlib import Path

import pytest

from retail_review.data import load_reviews, reset_caches
from retail_review.models import Decision
from retail_review.policy import topic_rate
from retail_review.tools.review_tools import (
    compare_topic_rate,
    get_supporting_reviews,
    validate_evidence_ids,
)


@pytest.fixture(autouse=True)
def _reset():
    reset_caches()
    yield
    reset_caches()


def test_three_scenario_decisions():
    rise = compare_topic_rate(
        "TrailStep-BOOT-001", "sole_separation", "2024-W40", "2024-W41"
    )
    assert rise["baseline"]["topic_mentions"] == 1
    assert rise["baseline"]["total_reviews"] == 20
    assert rise["current"]["topic_mentions"] == 6
    assert rise["current"]["total_reviews"] == 20
    assert rise["baseline"]["rate"] == pytest.approx(0.05)
    assert rise["current"]["rate"] == pytest.approx(0.30)
    assert rise["percentage_point_change"] == pytest.approx(25.0)
    assert rise["decision"] == Decision.FLAG_FOR_REVIEW.value

    flat = compare_topic_rate("PromoTee-TEE-002", "shrinkage", "2024-W40", "2024-W41")
    assert flat["baseline"]["topic_mentions"] == 2
    assert flat["baseline"]["total_reviews"] == 20
    assert flat["current"]["topic_mentions"] == 4
    assert flat["current"]["total_reviews"] == 40
    assert flat["baseline"]["rate"] == pytest.approx(0.10)
    assert flat["current"]["rate"] == pytest.approx(0.10)
    assert flat["percentage_point_change"] == pytest.approx(0.0)
    assert flat["decision"] == Decision.NO_MATERIAL_RISE.value

    low = compare_topic_rate(
        "MiniClip-CLIP-003", "adhesive_failure", "2024-W40", "2024-W41"
    )
    assert low["baseline"]["total_reviews"] == 3
    assert low["current"]["total_reviews"] == 4
    assert low["decision"] == Decision.INSUFFICIENT_EVIDENCE.value


def test_zero_denominator_returns_null_rate():
    assert topic_rate(0, 0) is None
    # Unknown week for a known SKU => zero reviews.
    result = compare_topic_rate(
        "TrailStep-BOOT-001", "sole_separation", "2099-W01", "2099-W02"
    )
    assert result["baseline"]["total_reviews"] == 0
    assert result["baseline"]["rate"] is None
    assert result["current"]["rate"] is None
    assert result["percentage_point_change"] is None
    assert result["decision"] == Decision.INSUFFICIENT_EVIDENCE.value


def test_unknown_sku_and_invalid_week_validation():
    unknown = compare_topic_rate("NO-SUCH-SKU", "sole_separation", "2024-W40", "2024-W41")
    assert unknown["code"] == "unknown_sku"
    bad_week = get_supporting_reviews("TrailStep-BOOT-001", "sole_separation", "W40", 3)
    assert bad_week["code"] == "invalid_argument"
    bad_limit = get_supporting_reviews(
        "TrailStep-BOOT-001", "sole_separation", "2024-W41", 999
    )
    assert bad_limit["code"] == "invalid_argument"


def test_duplicate_review_ids_counted_once(tmp_path: Path, monkeypatch):
    payload = {
        "meta": {"note": "dup test"},
        "reviews": [
            {
                "review_id": "REV-DUP-1",
                "sku": "Dup-SKU",
                "week": "2024-W40",
                "topic": "x",
                "text": "one",
            },
            {
                "review_id": "REV-DUP-1",
                "sku": "Dup-SKU",
                "week": "2024-W40",
                "topic": "x",
                "text": "dup",
            },
            {
                "review_id": "REV-DUP-2",
                "sku": "Dup-SKU",
                "week": "2024-W41",
                "topic": "x",
                "text": "two",
            },
            {
                "review_id": "REV-DUP-2",
                "sku": "Dup-SKU",
                "week": "2024-W41",
                "topic": "x",
                "text": "dup2",
            },
        ]
        + [
            {
                "review_id": f"REV-DUP-FILL-{i}",
                "sku": "Dup-SKU",
                "week": "2024-W40",
                "topic": "other",
                "text": "pad",
            }
            for i in range(9)
        ]
        + [
            {
                "review_id": f"REV-DUP-FILL2-{i}",
                "sku": "Dup-SKU",
                "week": "2024-W41",
                "topic": "other",
                "text": "pad",
            }
            for i in range(9)
        ],
    }
    fixture = tmp_path / "reviews.json"
    fixture.write_text(json.dumps(payload), encoding="utf-8")

    def fake_load():
        return payload["reviews"]

    monkeypatch.setattr("retail_review.tools.review_tools.load_reviews", fake_load)
    result = compare_topic_rate("Dup-SKU", "x", "2024-W40", "2024-W41")
    assert result["baseline"]["total_reviews"] == 10
    assert result["baseline"]["topic_mentions"] == 1
    assert result["current"]["total_reviews"] == 10
    assert result["current"]["topic_mentions"] == 1


def test_cross_sku_citation_rejection():
    accepted, rejected = validate_evidence_ids(
        sku="TrailStep-BOOT-001",
        topic="sole_separation",
        week="2024-W41",
        candidate_ids=["REV-TS-W41-01", "REV-PT-W41-01", "REV-TS-W41-01"],
    )
    assert accepted == ["REV-TS-W41-01"]
    assert rejected == ["REV-PT-W41-01"]


def test_supporting_reviews_bound_and_escape_unknown_ids():
    payload = get_supporting_reviews(
        "TrailStep-BOOT-001", "sole_separation", "2024-W41", limit=6
    )
    assert payload["count"] == 6
    ids = [r["review_id"] for r in payload["reviews"]]
    assert all(i.startswith("REV-TS-W41-") for i in ids)
    accepted, rejected = validate_evidence_ids(
        sku="TrailStep-BOOT-001",
        topic="sole_separation",
        week="2024-W41",
        candidate_ids=ids + ["REV-UNKNOWN"],
    )
    assert "REV-UNKNOWN" in rejected
    assert set(accepted) == set(ids)


def test_fixture_topic_label_note_present():
    raw = (Path(__file__).resolve().parents[1] / "src/retail_review/fixtures/reviews.json").read_text(
        encoding="utf-8"
    )
    assert "fixture labels" in raw.lower() or "Topics are fixture labels" in raw
    assert len(load_reviews()) > 50
