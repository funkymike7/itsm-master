"""G8 bind fields, invalidation reasons, and fail-closed errors."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict

ACTION_AUTHORIZE = "authorize_execution"
ACTION_DENY = "deny"
GRANTED = "approval.granted"
DENIED = "approval.denied"
INVALIDATED = "approval.invalidated"
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
CHANGE_OK = frozenset({"authorized", "scheduled"})
MAX_TTL_SECONDS = 7 * 24 * 3600

REASON_ARTIFACT = "artifact_digest_mismatch"
REASON_PARAMETER = "parameter_digest_mismatch"
REASON_TARGET = "target_mismatch"
REASON_ENVIRONMENT = "environment_mismatch"
REASON_POLICY = "policy_version_mismatch"
REASON_CHANGE = "change_id_mismatch"


class ApprovalValidationError(ValueError):
    """Request body is not a valid authorization bind."""


class SelfApprovalError(PermissionError):
    """Author cannot authorize their own package."""

    code = "self_approval_forbidden"


class RejectedSolutionError(PermissionError):
    """Rejected solutions cannot be authorized for execution."""

    code = "cannot_authorize_rejected"


class ApprovalExpiredError(ValueError):
    """expires_at is missing, in the past, or beyond the lab TTL."""

    code = "approval_expired"


class IdentityUnavailableError(RuntimeError):
    code = "identity_unavailable"


class AuditUnavailableError(RuntimeError):
    code = "audit_unavailable"


class Bind(BaseModel):
    model_config = ConfigDict(extra="ignore")

    artifact_sha256: str
    parameter_digest: str
    target_id: str
    environment: str
    policy_version: int
    change_id: str | None = None


def canonical_parameter_digest(parameters: dict[str, Any] | None) -> str:
    payload = parameters if isinstance(parameters, dict) else {}
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()
