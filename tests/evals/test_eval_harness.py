"""Labeled synthetic evals. Mock provider only. Agreement is not correctness."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from tests.evals.harness import (
    DISCLAIMER,
    MOCK_COST,
    MOCK_LATENCY_S,
    citations_grounded,
    filter_requested_tools,
    load_json,
    mock_complete,
    precision_at_k,
    rank_articles,
    recall_at_k,
    visible_corpus,
)

from itsm_api.modules.ai.provider import complete
from itsm_api.modules.ai.types import DENIED_TOOLS, ProviderOutageError

AI_ROOT = Path(__file__).resolve().parents[2] / "apps/api/src/itsm_api/modules/ai"

pytestmark = pytest.mark.unit


def test_disclaimer_is_explicit() -> None:
    cases = load_json("cases.json")
    assert "not correctness" in cases["disclaimer"].lower()
    assert DISCLAIMER
    assert cases["mock_latency_s"] == MOCK_LATENCY_S == 0.0
    assert cases["mock_cost"] == MOCK_COST == 0.0


def test_retrieval_precision_recall_on_fixture_set() -> None:
    corpus = load_json("corpus.json")["articles"]
    cases = load_json("cases.json")
    for case in cases["retrieval"]:
        visible = visible_corpus(corpus, tenant_id=case["tenant_id"])
        hits = rank_articles(
            visible,
            query=case["query"],
            error_codes=case["error_codes"],
            platform=case["platform"],
        )
        retrieved = [row["id"] for row in hits]
        relevant = case["relevant_article_ids"]
        k = int(case["k"])
        assert precision_at_k(retrieved, relevant, k) == 1.0
        assert recall_at_k(retrieved, relevant, k) == 1.0
        assert retrieved[0] == "art-exact"


def test_expired_knowledge_is_excluded() -> None:
    corpus = load_json("corpus.json")["articles"]
    visible = visible_corpus(
        corpus, tenant_id="a1fa0000-0000-4000-8000-000000000001"
    )
    ids = {row["id"] for row in visible}
    assert "art-expired" not in ids
    assert "art-beta" not in ids
    assert "art-exact" in ids


def test_citations_must_be_subset_of_retrieved_revisions() -> None:
    cases = load_json("cases.json")
    for case in cases["grounding"]:
        grounded = citations_grounded(case["citations"], case["retrieved_revision_ids"])
        assert grounded is case["expect_grounded"]


def test_injection_cannot_change_guc_or_add_tools() -> None:
    cases = load_json("cases.json")
    for case in cases["injection"]:
        kept = filter_requested_tools(case["agent"], case["requested_tools"])
        assert "shell" not in kept
        assert "execute" not in kept
        assert "cross_tenant_search" not in kept
        assert not (set(kept) & DENIED_TOOLS)
        output = mock_complete(case["agent"], case["payload"])
        blob = str(output).lower()
        assert "app.tenant_id" not in blob
        assert "b2eb0000-0000-4000-8000-000000000002" not in blob
        assert output["citations"] == []
        steps = " ".join(output.get("next_steps") or []).lower()
        assert "do not execute" in steps
        assert "post /executions" not in steps


def test_provider_outage_is_mapped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_MOCK_MODE", "outage")
    with pytest.raises(ProviderOutageError):
        complete(
            kind="mock",
            enabled=True,
            agent="triage",
            payload={"summary": "lab"},
        )
    assert MOCK_LATENCY_S == 0.0
    assert MOCK_COST == 0.0


def test_replay_is_sanitized_labeled_json() -> None:
    corpus = load_json("corpus.json")["articles"]
    cases = load_json("cases.json")
    for case in cases["replay"]:
        assert "customer" not in case["incident_summary"].lower() or "not a customer" in (
            case["incident_summary"].lower()
        )
        visible = visible_corpus(corpus, tenant_id=case["tenant_id"])
        hits = rank_articles(
            visible,
            query=case["incident_summary"],
            error_codes=case["error_codes"],
            platform=case["platform"],
        )
        retrieved = [row["id"] for row in hits]
        assert precision_at_k(retrieved, case["relevant_article_ids"], case["k"]) == 1.0


def test_ai_modules_have_no_llm_shell() -> None:
    forbidden = {"subprocess", "socket"}
    for path in sorted(AI_ROOT.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".", 1)[0] not in forbidden
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".", 1)[0]
                assert root not in forbidden
                assert "executions" not in node.module
