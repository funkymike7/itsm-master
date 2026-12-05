"""Identification scorecard: weights, gates, collisions, abstention."""

from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.errors import load_openapi
from itsm_api.modules.intelligence.scoring import (
    FACTOR_WEIGHTS,
    MIN_COVERAGE,
    MIN_MARGIN,
    TOTAL_WEIGHT,
    combine_factors,
    decide,
    discriminating_match,
    error_code_score,
    independent_scorecards,
    keyword_score,
    mean_scorecard_values,
    pattern_score,
    platform_conflict,
    platform_score,
    semantic_score,
)

ROOT = Path(__file__).resolve().parents[2]
ADR = ROOT / "docs/adr/0049-oi-identification-engine.md"
IDENTIFY = ROOT / "apps/api/src/itsm_api/modules/intelligence/identify.py"


@pytest.mark.unit
def test_spec_51_weights_sum_to_100() -> None:
    assert FACTOR_WEIGHTS["error_code"] == 25
    assert FACTOR_WEIGHTS["platform"] == 15
    assert FACTOR_WEIGHTS["keywords"] == 15
    assert FACTOR_WEIGHTS["pattern"] == 10
    assert FACTOR_WEIGHTS["semantic"] == 15
    assert FACTOR_WEIGHTS["llm"] == 10
    assert FACTOR_WEIGHTS["historical"] == 5
    assert FACTOR_WEIGHTS["environmental"] == 5
    assert sum(FACTOR_WEIGHTS.values()) == TOTAL_WEIGHT == 100
    assert MIN_COVERAGE == 60.0
    assert MIN_MARGIN == 10.0


@pytest.mark.unit
def test_missing_factors_are_unavailable_not_zero() -> None:
    combined = combine_factors(
        {
            "error_code": 100,
            "platform": None,
            "keywords": None,
            "pattern": None,
            "semantic": None,
            "llm": None,
            "historical": None,
            "environmental": None,
        }
    )
    assert combined["score"] == 100.0
    assert combined["coverage"] == 25.0
    assert combined["available_weight"] == 25


@pytest.mark.unit
def test_coverage_gate_blocks_identified() -> None:
    decision = decide(
        score=100.0,
        coverage=25.0,
        margin=100.0,
        discriminating=True,
        candidate_count=1,
    )
    assert decision == "AMBIGUOUS"


@pytest.mark.unit
def test_scoped_code_collision_excludes_other_platforms() -> None:
    assert error_code_score("429", "429") == 100.0
    assert platform_conflict("Anthropic API", "Azure Cosmos DB (NoSQL API)") is True
    assert platform_conflict("Anthropic API", "Anthropic API") is False
    assert platform_score("Anthropic API", "Anthropic API") == 100.0
    assert platform_score("Anthropic API", "Azure Cosmos DB (NoSQL API)") == 0.0
    assert platform_score("", "Anthropic API") is None


@pytest.mark.unit
def test_llm_abstention_does_not_fabricate_a_score() -> None:
    combined = combine_factors(
        {
            "error_code": 100,
            "platform": 100,
            "keywords": 75,
            "pattern": 100,
            "semantic": None,
            "llm": None,
            "historical": None,
            "environmental": None,
        }
    )
    assert combined["coverage"] == 65.0
    assert combined["score"] >= 90.0
    factors = {
        "error_code": 100.0,
        "platform": 100.0,
        "keywords": 75.0,
        "pattern": 100.0,
        "semantic": None,
        "llm": None,
        "historical": None,
        "environmental": None,
    }
    assert discriminating_match(factors) is True
    assert decide(
        score=combined["score"],
        coverage=combined["coverage"],
        margin=100.0,
        discriminating=True,
        candidate_count=1,
    ) == "IDENTIFIED"


@pytest.mark.unit
def test_scorecards_are_independent_and_not_averaged() -> None:
    identification = {"score": 94.0, "coverage": 65.0, "margin": 40.0, "factors": {}}
    cards = independent_scorecards(identification)
    assert cards["identification"]["score"] == 94.0
    assert cards["definition_quality"]["score"] is None
    assert cards["event_relationship"]["score"] is None
    assert cards["root_cause"]["score"] is None
    assert cards["business_impact"]["score"] is None
    assert cards["remediation_suitability"]["score"] is None
    assert mean_scorecard_values(cards) is None
    numeric = [
        card["score"]
        for card in cards.values()
        if isinstance(card.get("score"), (int, float))
    ]
    assert numeric == [94.0]


@pytest.mark.unit
def test_pattern_and_keyword_literal_matching() -> None:
    blob = "PostgreSQL connection exhaustion FATAL: too many connections for role"
    assert pattern_score(blob, "too many connections") == 100.0
    assert pattern_score(blob, "ORA-01017") == 0.0
    assert keyword_score(blob, "too many connections", "CAPACITY") == 75.0
    assert semantic_score("identical lab text", "identical lab text") == 100.0


@pytest.mark.unit
def test_openapi_stays_phase9_and_adr_exists() -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    assert ADR.is_file()
    text = IDENTIFY.read_text(encoding="utf-8")
    assert "POST /executions" not in text
    assert "Helix" not in text
    assert "theCandidate" not in text.lower()
