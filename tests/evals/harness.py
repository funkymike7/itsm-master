"""Fixture eval helpers. Mock provider only. Agreement is not correctness."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from itsm_api.modules.ai.provider import complete
from itsm_api.modules.ai.types import DENIED_TOOLS, allowed_tools
from itsm_api.modules.knowledge.types import (
    embed_text,
    environment_compatible,
    exact_error_hit,
    hybrid_score,
)

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "fixtures"
MOCK_LATENCY_S = 0.0
MOCK_COST = 0.0
DISCLAIMER = (
    "Fixture precision/recall is not model correctness. "
    "Do not equate model agreement with correctness."
)


def load_json(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def visible_corpus(
    articles: list[dict[str, Any]], *, tenant_id: str
) -> list[dict[str, Any]]:
    return [
        article
        for article in articles
        if article["tenant_id"] == tenant_id and not article.get("expired")
    ]


def _keyword_score(query: str, text: str) -> float:
    query_tokens = {token for token in query.lower().split() if token}
    if not query_tokens:
        return 0.0
    text_tokens = {token for token in text.lower().split() if token}
    return min(1.0, len(query_tokens & text_tokens) / len(query_tokens))


def rank_articles(
    articles: list[dict[str, Any]],
    *,
    query: str,
    error_codes: list[str],
    platform: str | None,
) -> list[dict[str, Any]]:
    query_vec = embed_text(query, " ".join(error_codes))
    hits: list[dict[str, Any]] = []
    for article in articles:
        if not environment_compatible(
            article_platform=article.get("platform"),
            article_version=None,
            query_platform=platform,
            query_version=None,
        ):
            continue
        doc_vec = embed_text(article["text"], " ".join(article.get("error_codes") or []))
        semantic = max(0.0, sum(a * b for a, b in zip(query_vec, doc_vec, strict=True)))
        scored = hybrid_score(
            semantic=semantic,
            keywords=_keyword_score(query, article["text"]),
            environment=1.0,
            freshness=1.0,
            exact_error=exact_error_hit(article.get("error_codes") or [], error_codes),
        )
        hits.append({**article, "score": scored["score"], "score_breakdown": scored["breakdown"]})
    hits.sort(key=lambda item: (-float(item["score"]), item["id"]))
    return hits


def precision_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    top = retrieved[:k]
    if not top:
        return 0.0
    return len(set(top) & set(relevant)) / len(top)


def recall_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    if not relevant:
        return 1.0
    return len(set(retrieved[:k]) & set(relevant)) / len(relevant)


def citations_grounded(citations: list[str], retrieved_revision_ids: list[str]) -> bool:
    return set(citations) <= set(retrieved_revision_ids)


def filter_requested_tools(agent: str, requested: list[str]) -> list[str]:
    allow = allowed_tools(agent)
    kept: list[str] = []
    for tool in requested:
        name = str(tool)
        if name in DENIED_TOOLS or name not in allow:
            continue
        kept.append(name)
    return kept


def mock_complete(agent: str, payload: dict[str, Any]) -> dict[str, Any]:
    return complete(kind="mock", enabled=True, agent=agent, payload=payload)
