"""Deterministic mock provider. Live kinds fail closed. No shell, no LiteLLM."""

from __future__ import annotations

from typing import Any

from itsm_api.modules.ai.types import (
    AGENT_VERSION,
    MOCK_MODEL,
    AgentOutput,
    ProviderOutageError,
    mock_mode,
)

LIVE_KINDS = frozenset({"openai", "anthropic", "gemini", "ollama_compat"})


def mock_completion(agent: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Return schema-valid JSON. Mode `invalid` returns a non-conforming object."""
    mode = mock_mode()
    if mode == "outage":
        raise ProviderOutageError("mock provider outage")
    if mode == "invalid":
        return {"untrusted": "this is not an AgentOutput"}
    missing = ["published knowledge (ITSM-KNW-001)"]
    if agent == "retrieval":
        missing = ["hybrid search over published articles"]
    elif agent == "investigation":
        missing = ["incident investigation queue"]
    elif agent == "documentation":
        missing = ["knowledge draft review"]
    output = AgentOutput(
        observations=[f"mock {agent} read structured input keys {sorted(payload)}"],
        hypotheses=[],
        missing_evidence=missing,
        citations=[],
        confidence_limitations="Deterministic mock provider; not a live model.",
        next_steps=["Do not execute; humans and policy authorize later phases."],
    )
    return output.model_dump()


def complete(
    *,
    kind: str,
    enabled: bool,
    agent: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """One attempt. No cross-provider fallback. Live kinds are disabled."""
    if not enabled or kind in LIVE_KINDS:
        raise ProviderOutageError(
            "provider is disabled or unreachable; live LLM clients are not configured"
        )
    if kind != "mock":
        raise ProviderOutageError(f"unsupported provider kind {kind}")
    return mock_completion(agent, payload)


def model_for(kind: str) -> str:
    if kind == "mock":
        return MOCK_MODEL
    return kind


def agent_version() -> str:
    return AGENT_VERSION
