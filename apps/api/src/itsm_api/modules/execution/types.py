"""Execution states, events, and fail-closed gate errors."""

from __future__ import annotations

from datetime import UTC, datetime

REQUESTED = "execution.requested"
STARTED = "execution.started"
COMPLETED = "execution.completed"
FAILED = "execution.failed"
VALIDATION_FAILED = "execution.validation_failed"
VALIDATION_RECORDED = "execution.validated"

STATES = (
    "queued",
    "started",
    "completed",
    "failed",
    "denied",
    "cancelled",
    "validation_failed",
)
RECOVERED_STATUSES = frozenset({"ready", "healthy"})
LAB_ENVIRONMENT = "lab"
IMPLEMENTED_RISKS = frozenset({"R0", "R1"})
READ_CAPABILITIES = frozenset(
    {
        "get_target_metadata",
        "collect_diagnostics",
        "get_execution_status",
        "validate_parameters",
        "check_preconditions",
        "simulate",
        "validate_outcome",
    }
)
EXECUTE_CAPABILITY = "execute_approved_action"


def now_utc() -> datetime:
    return datetime.now(UTC)


class GateError(PermissionError):
    """A required execution gate failed. code is the RFC 9457 problem code."""

    code = "gates_incomplete"
    http_status = 403
    title = "Forbidden"


class ApprovalMissingError(GateError):
    code = "approval_missing"


class ApprovalInvalidatedError(GateError):
    code = "approval_invalidated"


class ArtifactMismatchError(GateError):
    code = "artifact_digest_mismatch"


class ParameterMismatchError(GateError):
    code = "parameter_digest_mismatch"


class TargetMismatchError(GateError):
    code = "target_mismatch"


class ApprovalExpiredError(GateError):
    code = "approval_expired"


class SelfExecutionError(GateError):
    code = "self_execution_forbidden"


class RejectedSolutionError(GateError):
    code = "cannot_execute_rejected"


class RiskDeniedError(GateError):
    code = "risk_denied"


class PolicyDeniedError(GateError):
    code = "policy_denied"


class ExecuteAutomaticallyError(GateError):
    code = "execute_automatically_denied"


class TargetNotAllowedError(GateError):
    code = "target_not_allowed"


class SelfValidationError(GateError):
    code = "self_validation_forbidden"


class MissingExecutionError(LookupError):
    code = "not_found"


class ExecutionValidationError(ValueError):
    """Request body is not a valid execution request."""


class RunnerUnavailableError(RuntimeError):
    code = "runner_unavailable"
    http_status = 503
    title = "Service Unavailable"


class IdentityUnavailableError(RuntimeError):
    code = "identity_unavailable"
    http_status = 503
    title = "Service Unavailable"


class AuditUnavailableError(RuntimeError):
    code = "audit_unavailable"
    http_status = 503
    title = "Service Unavailable"


class PolicyUnavailableError(RuntimeError):
    code = "policy_unavailable"
    http_status = 503
    title = "Service Unavailable"
