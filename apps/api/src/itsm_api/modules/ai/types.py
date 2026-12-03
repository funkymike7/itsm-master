"""Agent schemas, redaction, and gateway errors. No live provider clients."""

from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

START_AGENTS = ("triage", "retrieval", "investigation", "documentation")
AgentName = Literal["triage", "retrieval", "investigation", "documentation"]

PROVIDER_KINDS = ("mock", "openai", "anthropic", "gemini", "ollama_compat")
INVOCATION_STATUSES = (
    "ok",
    "schema_invalid",
    "provider_outage",
    "budget_exhausted",
)
MOCK_MODEL = "mock-lab-v1"
AGENT_VERSION = "itsm-mock/0.1.0"
DEFAULT_PROVIDER = "mock"
DEFAULT_BUDGET_TOKENS = 4096
MAX_EVIDENCE_IDS = 32
MAX_RETRY_ATTEMPTS = 1
MOCK_MODE_ENV = "AI_MOCK_MODE"

SECRET_RE = re.compile(
    r"(?i)(?:sk-[A-Za-z0-9]{8,}|password\s*[:=]\s*\S+|api[_-]?key\s*[:=]\s*\S+)"
)

# Tool allowlists are enforced outside prompts. Ticket text cannot add tools.
TOOL_ALLOWLIST: dict[str, frozenset[str]] = {
    "triage": frozenset(),
    "retrieval": frozenset(),
    "investigation": frozenset({"extract_context", "search_knowledge"}),
    "documentation": frozenset(),
}
DENIED_TOOLS = frozenset(
    {
        "execute",
        "shell",
        "bash",
        "http_fetch",
        "credential_read",
        "cross_tenant_search",
        "post_executions",
    }
)


class AiValidationError(ValueError):
    """Structured invocation input is not valid."""


class ProviderOutageError(Exception):
    """Provider is disabled, unreachable, or the mock outage flag is set."""

    def __init__(self, message: str, *, invocation: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.invocation = invocation


class AgentOutput(BaseModel):
    """Shared output envelope. Observations are not hypotheses."""

    model_config = ConfigDict(extra="forbid")

    observations: list[str]
    hypotheses: list[str]
    missing_evidence: list[str]
    citations: list[str]
    confidence_limitations: str
    next_steps: list[str]


class TriageInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    summary: str = Field(min_length=1)
    description: str = ""
    severity: str = "info"
    service: str | None = None


class RetrievalInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    query: str = Field(min_length=1)
    error_codes: list[str] = Field(default_factory=list)
    platform: str | None = None


class InvestigationInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    incident_summary: str = Field(min_length=1)
    symptoms: str = ""
    error_codes: list[str] = Field(default_factory=list)


class DocumentationInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(min_length=1)
    facts: list[str] = Field(default_factory=list)


INPUT_MODELS: dict[str, type[BaseModel]] = {
    "triage": TriageInput,
    "retrieval": RetrievalInput,
    "investigation": InvestigationInput,
    "documentation": DocumentationInput,
}

PROMPT_TEXT = {
    "triage": "Classify the structured incident fields. Do not call tools.",
    "retrieval": "Search is not enabled in ITSM-AI-001. List missing evidence.",
    "investigation": "Separate observations from hypotheses. Do not execute.",
    "documentation": "Outline documentation from supplied facts only.",
}


def mock_mode() -> str:
    raw = os.environ.get(MOCK_MODE_ENV, "ok").strip().lower()
    if raw in {"ok", "outage", "invalid", "budget"}:
        return raw
    return "ok"


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def redact(value: Any) -> Any:
    if isinstance(value, str):
        return SECRET_RE.sub("[REDACTED]", value)
    if isinstance(value, dict):
        return {str(key): redact(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def input_digest(payload: Any) -> str:
    return hashlib.sha256(canonical_json(redact(payload)).encode()).hexdigest()


def estimate_tokens(payload: Any) -> int:
    return max(1, len(canonical_json(payload)) // 4)


def allowed_tools(agent: str) -> frozenset[str]:
    return TOOL_ALLOWLIST.get(agent, frozenset())


def parse_agent_input(agent: str, raw: Any) -> dict[str, Any]:
    if agent not in INPUT_MODELS:
        raise AiValidationError(
            f"agent must be one of {', '.join(START_AGENTS)}"
        )
    if not isinstance(raw, dict):
        raise AiValidationError("input must be a JSON object")
    try:
        return INPUT_MODELS[agent].model_validate(raw).model_dump()
    except ValidationError as exc:
        raise AiValidationError(f"input does not match the {agent} schema") from exc


def parse_agent_output(raw: Any) -> AgentOutput | None:
    try:
        return AgentOutput.model_validate(raw)
    except (ValidationError, TypeError, ValueError):
        return None


def output_schema() -> dict[str, Any]:
    return AgentOutput.model_json_schema()


def input_schema(agent: str) -> dict[str, Any]:
    return INPUT_MODELS[agent].model_json_schema()
