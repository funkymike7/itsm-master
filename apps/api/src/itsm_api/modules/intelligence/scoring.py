"""Identification scorecard (spec 5.1). Never average the six scorecards."""

from __future__ import annotations

import re
from typing import Any

from itsm_api.modules.knowledge.types import hash_to_vector

SCORING_PROFILE_ID = "oi-identification-v1"
SCORING_PROFILE_VERSION = 1

# Spec §5.1. Each factor is 0–100 or unavailable (None).
FACTOR_WEIGHTS: dict[str, int] = {
    "error_code": 25,
    "platform": 15,
    "keywords": 15,
    "pattern": 10,
    "semantic": 15,
    "llm": 10,
    "historical": 5,
    "environmental": 5,
}
TOTAL_WEIGHT = 100
MIN_COVERAGE = 60.0
MIN_MARGIN = 10.0
IDENTIFIED_MIN = 90.0
AMBIGUOUS_MIN = 75.0
CANDIDATE_CAP = 50
NO_STABLE_CODE = "MESSAGE"
# Hash-to-vector cosine below this is noise, not usable semantic evidence.
MIN_SEMANTIC_SCORE = 15.0

DECISIONS = ("IDENTIFIED", "AMBIGUOUS", "UNKNOWN", "PENDING", "FAILED")
LLM_STATUSES = ("abstained", "scored", "outage", "invalid")

INDEPENDENT_SCORECARDS = (
    "identification",
    "definition_quality",
    "event_relationship",
    "root_cause",
    "business_impact",
    "remediation_suitability",
)

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    {
        "a",
        "an",
        "and",
        "api",
        "db",
        "for",
        "generic",
        "http",
        "https",
        "in",
        "of",
        "on",
        "or",
        "rest",
        "the",
        "to",
    }
)


def tokens(text: str | None) -> set[str]:
    found = set(_TOKEN.findall((text or "").lower()))
    return {item for item in found if item not in _STOP and len(item) >= 2}


def clamp_factor(value: float) -> float:
    return max(0.0, min(100.0, float(value)))


def combine_factors(factor_scores: dict[str, float | None]) -> dict[str, float]:
    """Normalize by available weight. Coverage uses the full 100-point denominator."""
    available = 0.0
    weighted = 0.0
    for name, weight in FACTOR_WEIGHTS.items():
        raw = factor_scores.get(name)
        if raw is None:
            continue
        available += weight
        weighted += weight * (clamp_factor(raw) / 100.0)
    if available <= 0:
        return {"score": 0.0, "coverage": 0.0, "available_weight": 0.0}
    score = 100.0 * weighted / available
    coverage = 100.0 * available / TOTAL_WEIGHT
    return {
        "score": round(score, 2),
        "coverage": round(coverage, 2),
        "available_weight": available,
    }


def error_code_score(event_code: str, definition_code: str) -> float | None:
    event_code = (event_code or "").strip()
    definition_code = (definition_code or "").strip()
    if not event_code:
        return None
    if not definition_code or definition_code.upper() == NO_STABLE_CODE:
        return 0.0
    if event_code.casefold() == definition_code.casefold():
        return 100.0
    return 0.0


def platform_conflict(event_platform: str, product_label: str) -> bool:
    """True when both sides name a product and share no significant tokens."""
    event_tokens = tokens(event_platform)
    product_tokens = tokens(product_label)
    if not event_tokens or not product_tokens:
        return False
    return event_tokens.isdisjoint(product_tokens)


def platform_score(event_platform: str, product_label: str) -> float | None:
    event_platform = (event_platform or "").strip()
    if not event_platform:
        return None
    event_tokens = tokens(event_platform)
    product_tokens = tokens(product_label)
    if not event_tokens or not product_tokens:
        return None
    if event_tokens <= product_tokens or product_tokens <= event_tokens:
        return 100.0
    overlap = event_tokens & product_tokens
    if not overlap:
        return 0.0
    return round(100.0 * len(overlap) / max(len(event_tokens), len(product_tokens)), 2)


def keyword_score(event_text: str, pattern: str, category: str) -> float | None:
    positives = {item for item in tokens(pattern) | tokens(category) if len(item) >= 3}
    if not positives:
        return None
    matched = positives & tokens(event_text)
    return round(100.0 * len(matched) / len(positives), 2)


def pattern_score(event_text: str, message_pattern: str) -> float | None:
    needle = (message_pattern or "").strip()
    if not needle or needle.upper() == NO_STABLE_CODE:
        return None
    hay = (event_text or "").lower()
    if needle.lower() in hay:
        return 100.0
    return 0.0


def semantic_score(event_text: str, definition_text: str) -> float | None:
    left = (event_text or "").strip()
    right = (definition_text or "").strip()
    if not left or not right:
        return None
    vec_left = hash_to_vector(left)
    vec_right = hash_to_vector(right)
    cosine = sum(a * b for a, b in zip(vec_left, vec_right, strict=True))
    # Lab hash-to-vector is not a calibrated probability. Weak cosine is
    # unavailable evidence, not a near-zero score that punishes a code match.
    mapped = clamp_factor(max(0.0, cosine) * 100.0)
    if mapped < MIN_SEMANTIC_SCORE:
        return None
    return round(mapped, 2)


def discriminating_match(factor_scores: dict[str, float | None]) -> bool:
    code = factor_scores.get("error_code")
    pattern = factor_scores.get("pattern")
    return (code is not None and code >= 100.0) or (pattern is not None and pattern >= 100.0)


def decide(
    *,
    score: float,
    coverage: float,
    margin: float,
    discriminating: bool,
    candidate_count: int,
) -> str:
    if candidate_count <= 0:
        return "UNKNOWN"
    gates = coverage >= MIN_COVERAGE and margin >= MIN_MARGIN and discriminating
    if score >= IDENTIFIED_MIN and gates:
        return "IDENTIFIED"
    if score >= AMBIGUOUS_MIN or (score >= IDENTIFIED_MIN and not gates):
        return "AMBIGUOUS"
    return "UNKNOWN"


def independent_scorecards(identification: dict[str, Any]) -> dict[str, Any]:
    """Five later scorecards stay null. Do not average them with identification."""
    cards: dict[str, Any] = {"identification": identification}
    for name in INDEPENDENT_SCORECARDS[1:]:
        cards[name] = {
            "score": None,
            "coverage": 0.0,
            "status": "not_computed",
        }
    return cards


def mean_scorecard_values(scorecards: dict[str, Any]) -> None:
    """Guard: callers must not turn this into a permission. Always None."""
    del scorecards
    return None
