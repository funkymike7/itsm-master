"""Policy document, evaluation input, and fail-closed errors."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from itsm_api.lab import POL_LAB_KEY

POLICY_PUBLISHED = "policy.published"
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
CHANGE_OK = frozenset({"authorized", "scheduled", "standard"})
IMPLEMENTED_RISKS = frozenset({"R0", "R1"})
LAB_POLICY_KEY = POL_LAB_KEY

EMBEDDED_LAB_POLICY: dict[str, Any] = {
    "id": POL_LAB_KEY,
    "allowed_environments": ["lab"],
    "allowed_risks": ["R0", "R1"],
    "allowed_capabilities": [
        "get_target_metadata",
        "collect_diagnostics",
        "get_execution_status",
        "validate_parameters",
        "check_preconditions",
        "simulate",
        "validate_outcome",
    ],
    "require_change_for_risks": ["R1"],
    "require_g8_for_risks": ["R1"],
    "require_isolated_tests_for_risks": ["R1"],
}


class PolicyValidationError(ValueError):
    """Published policy body is invalid."""


class PolicyUnavailableError(RuntimeError):
    """No bound policy revision; fail closed."""

    code = "policy_unavailable"


class IdentityUnavailableError(RuntimeError):
    """Caller identity is missing; fail closed."""

    code = "identity_unavailable"


class AuditUnavailableError(RuntimeError):
    """Audit insert failed; fail closed."""

    code = "audit_unavailable"


class PolicyDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    allowed_environments: list[str]
    allowed_risks: list[str]
    allowed_capabilities: list[str]
    require_change_for_risks: list[str] = Field(default_factory=list)
    require_g8_for_risks: list[str] = Field(default_factory=list)
    require_isolated_tests_for_risks: list[str] = Field(default_factory=list)


class EvaluationInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    artifact_digest: str | None = None
    parameter_digest: str | None = None
    target_id: str | None = None
    environment: str | None = None
    risk: str | None = None
    capability: str | None = None
    policy_version: int | None = None
    change_state: str | None = None
    isolated_tests_recorded: bool = False
    approval_present: bool = False
    approval_expired: bool = False
    execute_automatically: bool = False
    actor: str | None = None


class EvaluationResult(BaseModel):
    decision: Literal["allow", "deny"]
    reasons: list[str]
    policy_key: str | None = None
    policy_version: int | None = None
    policy_digest: str | None = None
    record_version: int = 1


def canonical_policy_bytes(document: dict[str, Any]) -> bytes:
    return json.dumps(
        document, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def digest_policy(document: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_policy_bytes(document)).hexdigest()


def lab_policy_path() -> Path:
    here = Path(__file__).resolve()
    for parent in (here, *here.parents):
        candidate = parent / "policies" / "lab-execution.yaml"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("policies/lab-execution.yaml is not on disk")


def load_lab_policy_document() -> dict[str, Any]:
    try:
        path = lab_policy_path()
    except FileNotFoundError:
        return PolicyDocument.model_validate(EMBEDDED_LAB_POLICY).model_dump()
    import yaml

    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise PolicyValidationError("lab policy source must be a mapping")
    return PolicyDocument.model_validate(payload).model_dump()
