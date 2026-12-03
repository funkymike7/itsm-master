"""Ranking constants, hash-to-vector, exact error outranks weak semantic."""

from __future__ import annotations

import math

import pytest

from itsm_api.modules.knowledge.types import (
    EMBEDDING_DIM,
    RANK_ENVIRONMENT,
    RANK_EXACT_ERROR,
    RANK_FRESHNESS,
    RANK_HISTORICAL,
    RANK_KEYWORDS,
    RANK_SEMANTIC,
    cosine_similarity,
    embed_text,
    environment_compatible,
    exact_error_hit,
    hash_to_vector,
    hybrid_score,
)


@pytest.mark.unit
def test_ranking_constants_match_spec_weights() -> None:
    assert RANK_SEMANTIC == 0.30
    assert RANK_KEYWORDS == 0.20
    assert RANK_ENVIRONMENT == 0.20
    assert RANK_HISTORICAL == 0.15
    assert RANK_FRESHNESS == 0.15
    assert abs(
        RANK_SEMANTIC + RANK_KEYWORDS + RANK_ENVIRONMENT + RANK_HISTORICAL + RANK_FRESHNESS - 1.0
    ) < 1e-9
    assert RANK_EXACT_ERROR == 1.0


@pytest.mark.unit
def test_hash_to_vector_is_deterministic_and_normalized() -> None:
    left = hash_to_vector("memory pressure in cluster")
    right = hash_to_vector("memory pressure in cluster")
    assert len(left) == EMBEDDING_DIM
    assert left == right
    norm = math.sqrt(sum(value * value for value in left))
    assert abs(norm - 1.0) < 1e-6
    other = hash_to_vector("tls certificate expired")
    assert left != other


@pytest.mark.unit
def test_exact_error_outranks_weak_semantic_neighbor() -> None:
    query = embed_text("memory pressure in cluster")
    neighbor = embed_text("memory pressure in cluster")
    exact_doc = embed_text("tls certificate expired on the edge balancer")

    def sim(left: list[float], right: list[float]) -> float:
        return max(0.0, sum(a * b for a, b in zip(left, right, strict=True)))

    neighbor_sem = sim(query, neighbor)
    exact_sem = sim(query, exact_doc)
    assert neighbor_sem > exact_sem

    neighbor_hit = hybrid_score(
        semantic=neighbor_sem,
        keywords=1.0,
        environment=1.0,
        freshness=1.0,
        exact_error=0.0,
    )
    exact_hit = hybrid_score(
        semantic=exact_sem,
        keywords=0.0,
        environment=1.0,
        freshness=1.0,
        exact_error=exact_error_hit(["LAB-EXACT-001"], ["LAB-EXACT-001"]),
    )
    assert exact_hit["score"] > neighbor_hit["score"]


@pytest.mark.unit
def test_incompatible_platform_is_filtered() -> None:
    assert environment_compatible(
        article_platform="linux",
        article_version="1.0",
        query_platform="windows",
        query_version=None,
    ) is False
    assert environment_compatible(
        article_platform="linux",
        article_version="1.0",
        query_platform="linux",
        query_version=None,
    ) is True


@pytest.mark.unit
def test_cosine_similarity_clamps() -> None:
    assert cosine_similarity(0.0) == 1.0
    assert cosine_similarity(1.0) == 0.0
    assert cosine_similarity(2.0) == 0.0
