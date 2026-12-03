"""Ranking constants, hash-to-vector embeddings, and validation errors."""

from __future__ import annotations

import hashlib
import math
import re
from datetime import UTC, datetime
from typing import Any

# Spec §7 illustrative weights. Not calibrated on labeled history.
RANK_SEMANTIC = 0.30
RANK_KEYWORDS = 0.20
RANK_ENVIRONMENT = 0.20
RANK_HISTORICAL = 0.15
RANK_FRESHNESS = 0.15
# Additive lab boost so an exact error-code hit outranks a weak semantic neighbor.
# Not one of the spec weights; documented so it is not mistaken for a calibrated value.
RANK_EXACT_ERROR = 1.0

HISTORICAL_SUCCESS_DEFAULT = 0.0
EMBEDDING_DIM = 768
EMBEDDING_MODEL_ID = "hash-to-vector-v1"
FRESH_DAYS = 90
STALE_DAYS = 365

LIFECYCLES = (
    "draft",
    "technical_review",
    "testing",
    "approved",
    "published",
    "revalidation_required",
    "retired",
)
VISIBILITIES = ("internal", "public")
MAX_ERROR_CODES = 32
_TOKEN = re.compile(r"[a-z0-9]+")


REVIEW_ACTIONS = ("request_changes", "approve_documentation", "reject")
SOLUTION_STATES = (
    "generated",
    "recommended",
    "review_requested",
    "changes_requested",
    "approved",
    "rejected",
    "failed",
)
LIFECYCLE_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"technical_review"}),
    "technical_review": frozenset({"testing", "draft"}),
    "testing": frozenset({"approved", "draft"}),
    "approved": frozenset({"published", "draft"}),
    "published": frozenset({"revalidation_required", "retired"}),
    "revalidation_required": frozenset({"technical_review", "retired", "draft"}),
    "retired": frozenset(),
}


class KnowledgeValidationError(ValueError):
    """Request body is not valid."""


class KnowledgeCitationError(KnowledgeValidationError):
    """A citation is not in the retrieval/investigation evidence set."""


class KnowledgeTransitionError(KnowledgeValidationError):
    """Article or solution lifecycle transition is not allowed."""


def allowed_lifecycle_targets(current: str) -> frozenset[str]:
    return LIFECYCLE_TRANSITIONS.get(current, frozenset())


def validate_lifecycle_transition(current: str, target: str, *, reason: str | None) -> None:
    if target not in allowed_lifecycle_targets(current):
        raise KnowledgeTransitionError(f"cannot transition from {current} to {target}")
    if target == "draft" and current != "draft" and not (reason and str(reason).strip()):
        raise KnowledgeTransitionError("reason is required when returning to draft")


def hash_to_vector(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic embedding for CI. No model API, no GPU (D23)."""
    tokens = _TOKEN.findall((text or "").lower())
    if not tokens:
        tokens = ["empty"]
    vec = [0.0] * dim
    for index, token in enumerate(tokens):
        digest = hashlib.sha256(f"{index}:{token}".encode()).digest()
        for offset in range(0, 32, 4):
            bucket = int.from_bytes(digest[offset : offset + 4], "big") % dim
            sign = 1.0 if digest[offset] % 2 == 0 else -1.0
            vec[bucket] += sign
    norm = math.sqrt(sum(value * value for value in vec)) or 1.0
    return [value / norm for value in vec]


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{value:.8f}" for value in values) + "]"


def embed_text(*parts: str) -> list[float]:
    return hash_to_vector(" ".join(part for part in parts if part))


def cosine_similarity(distance: float) -> float:
    return max(0.0, min(1.0, 1.0 - float(distance)))


def clamp_unit(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def environment_compatible(
    *,
    article_platform: str | None,
    article_version: str | None,
    query_platform: str | None,
    query_version: str | None,
) -> bool:
    if query_platform and article_platform and article_platform.lower() != query_platform.lower():
        return False
    if query_version and article_version and article_version.lower() != query_version.lower():
        return False
    return True


def environment_score(
    *,
    article_platform: str | None,
    article_version: str | None,
    query_platform: str | None,
    query_version: str | None,
) -> float:
    if not environment_compatible(
        article_platform=article_platform,
        article_version=article_version,
        query_platform=query_platform,
        query_version=query_version,
    ):
        return 0.0
    return 1.0


def freshness_score(last_verified_at: datetime | None, *, now: datetime | None = None) -> float:
    if last_verified_at is None:
        return 1.0
    current = now or datetime.now(UTC)
    if last_verified_at.tzinfo is None:
        last_verified_at = last_verified_at.replace(tzinfo=UTC)
    age_days = (current - last_verified_at.astimezone(UTC)).days
    if age_days <= FRESH_DAYS:
        return 1.0
    if age_days <= STALE_DAYS:
        return 0.5
    return 0.25


def exact_error_hit(article_codes: list[str], query_codes: list[str]) -> float:
    if not query_codes:
        return 0.0
    article = {code.lower() for code in article_codes}
    return 1.0 if any(code.lower() in article for code in query_codes) else 0.0


def hybrid_score(
    *,
    semantic: float,
    keywords: float,
    environment: float,
    freshness: float,
    exact_error: float,
    historical: float = HISTORICAL_SUCCESS_DEFAULT,
) -> dict[str, Any]:
    breakdown = {
        "semantic": clamp_unit(semantic),
        "keywords": clamp_unit(keywords),
        "environment": clamp_unit(environment),
        "historical": clamp_unit(historical),
        "freshness": clamp_unit(freshness),
        "exact_error": clamp_unit(exact_error),
    }
    total = (
        RANK_SEMANTIC * breakdown["semantic"]
        + RANK_KEYWORDS * breakdown["keywords"]
        + RANK_ENVIRONMENT * breakdown["environment"]
        + RANK_HISTORICAL * breakdown["historical"]
        + RANK_FRESHNESS * breakdown["freshness"]
        + RANK_EXACT_ERROR * breakdown["exact_error"]
    )
    return {"score": total, "breakdown": breakdown}
