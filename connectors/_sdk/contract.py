"""Capability contract. Execute stays compiled out until a later ADR.

Unsupported operations raise CapabilityUnsupportedError. Callers that expose
the SDK over HTTP should map ConnectorError.code to RFC 9457
application/problem+json (status from ConnectorError.http_status).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

CAPABILITIES = (
    "discover_capabilities",
    "test_connection",
    "get_target_metadata",
    "collect_diagnostics",
    "validate_parameters",
    "check_preconditions",
    "simulate",
    "execute_approved_action",
    "get_execution_status",
    "validate_outcome",
    "request_rollback",
    "cancel_execution",
)

PROBLEM_TYPE_BASE = "https://itsm.local/problems"
DEFAULT_TIMEOUT_SECONDS = 120
LAB_ENVIRONMENT = "lab"

R0_READ_CAPABILITIES = frozenset(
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


class ConnectorError(Exception):
    """Typed connector failure. code is the RFC 9457 problem code."""

    code = "connector_error"
    http_status = 500
    retryable = False
    title = "Connector error"

    def as_problem(self, *, instance: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {
            "type": f"{PROBLEM_TYPE_BASE}/{self.code.replace('_', '-')}",
            "title": self.title,
            "status": self.http_status,
            "code": self.code,
            "detail": str(self),
            "retryable": self.retryable,
        }
        if instance is not None:
            body["instance"] = instance
        return body


class ExecutionDisabledError(ConnectorError, RuntimeError):
    """State-changing execute is compiled out."""

    code = "execution_disabled"
    http_status = 403
    title = "Execution disabled"


class CapabilityUnsupportedError(ConnectorError, LookupError):
    """The adapter does not implement this capability for the target."""

    code = "capability_unsupported"
    http_status = 422
    title = "Capability unsupported"


class InvalidParameterError(ConnectorError, ValueError):
    """Typed input failed validation."""

    code = "invalid_parameter"
    http_status = 400
    title = "Invalid parameter"


class TargetNotFoundError(ConnectorError, LookupError):
    """Target identity is unknown to this mock inventory."""

    code = "target_not_found"
    http_status = 404
    title = "Target not found"


class ConnectorUnavailableError(ConnectorError):
    """Provider or transport is down. Mapped to RFC 9457 503."""

    code = "connector_unavailable"
    http_status = 503
    retryable = True
    title = "Connector unavailable"


class PreconditionFailedError(ConnectorError):
    """check_preconditions failed (wrong environment, missing target, etc.)."""

    code = "precondition_failed"
    http_status = 409
    title = "Precondition failed"


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int
    retryable_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class TargetRef:
    target_id: str
    environment: str = LAB_ENVIRONMENT
    tenant_id: str | None = None
    platform: str | None = None
    host: str | None = None


@dataclass(frozen=True)
class TargetMetadata:
    target_id: str
    environment: str
    platform: str
    kind: str
    labels: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Diagnostics:
    target_id: str
    status: str
    memory_bytes: int
    events: tuple[dict[str, str], ...]
    mutated: bool = False


@dataclass(frozen=True)
class ParameterCheck:
    valid: bool
    errors: tuple[str, ...] = ()


@dataclass(frozen=True)
class PreconditionCheck:
    ok: bool
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class SimulationResult:
    capability: str
    target_id: str
    predicted: Diagnostics
    dry_run_supported: bool
    mutated: bool = False


@dataclass(frozen=True)
class ExecutionStatus:
    target_id: str
    state: str
    execute_enabled: bool
    detail: str


@dataclass(frozen=True)
class OutcomeValidation:
    target_id: str
    recovered: bool
    observations: Diagnostics
    independent: bool = True


class Connector(Protocol):
    def discover_capabilities(self) -> list[str]: ...

    def test_connection(self) -> bool: ...

    def get_target_metadata(self, target: TargetRef) -> TargetMetadata: ...

    def collect_diagnostics(self, target: TargetRef) -> Diagnostics: ...

    def validate_parameters(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> ParameterCheck: ...

    def check_preconditions(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> PreconditionCheck: ...

    def simulate(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> SimulationResult: ...

    def execute_approved_action(self, *args: Any, **kwargs: Any) -> None: ...

    def get_execution_status(self, target: TargetRef) -> ExecutionStatus: ...

    def validate_outcome(self, target: TargetRef) -> OutcomeValidation: ...

    def request_rollback(self, target: TargetRef) -> None: ...

    def cancel_execution(self, target: TargetRef) -> None: ...
