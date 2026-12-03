"""In-memory Azure mock. Honest unimplemented reads. Execute compiled out.

Candidate boundary: Azure management APIs, Kubernetes API. No Azure SDK.
"""

from __future__ import annotations

from typing import Any

from _sdk.contract import (
    CAPABILITIES,
    DEFAULT_TIMEOUT_SECONDS,
    CapabilityUnsupportedError,
    ExecutionDisabledError,
    ExecutionStatus,
    ParameterCheck,
    PreconditionCheck,
    RetryPolicy,
    SimulationResult,
    TargetMetadata,
    TargetRef,
)

EXECUTE_ENABLED = False
UNIMPLEMENTED = (
    "Azure R0 diagnostics are not implemented; D48 AWS is the implemented family"
)
READ_RETRY = RetryPolicy(max_attempts=1)
EXECUTE_RETRY = RetryPolicy(max_attempts=0)


class AzureAdapter:
    """Azure mock. Discover/test only; other reads are capability_unsupported."""

    execute_enabled: bool = EXECUTE_ENABLED
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    read_retry: RetryPolicy = READ_RETRY
    execute_retry: RetryPolicy = EXECUTE_RETRY

    def __init__(self, *, tenant_id: str | None = None) -> None:
        self.tenant_id = tenant_id

    def discover_capabilities(self) -> list[str]:
        return list(CAPABILITIES)

    def test_connection(self) -> bool:
        return True

    def get_target_metadata(self, target: TargetRef) -> TargetMetadata:
        raise CapabilityUnsupportedError(UNIMPLEMENTED)

    def collect_diagnostics(self, target: TargetRef) -> Any:
        raise CapabilityUnsupportedError(UNIMPLEMENTED)

    def validate_parameters(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> ParameterCheck:
        if capability not in CAPABILITIES:
            raise CapabilityUnsupportedError(
                f"capability {capability} is not in the contract"
            )
        if capability == "execute_approved_action":
            raise ExecutionDisabledError("execute_approved_action is compiled out")
        if capability in {"discover_capabilities", "test_connection"}:
            return ParameterCheck(valid=True, errors=())
        raise CapabilityUnsupportedError(UNIMPLEMENTED)

    def check_preconditions(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> PreconditionCheck:
        self.validate_parameters(target, capability, parameters)
        return PreconditionCheck(ok=True, reasons=())

    def simulate(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> SimulationResult:
        raise CapabilityUnsupportedError(UNIMPLEMENTED)

    def execute_approved_action(self, *args: Any, **kwargs: Any) -> None:
        raise ExecutionDisabledError("execute_approved_action is compiled out")

    def get_execution_status(self, target: TargetRef) -> ExecutionStatus:
        raise CapabilityUnsupportedError(UNIMPLEMENTED)

    def validate_outcome(self, target: TargetRef) -> Any:
        raise CapabilityUnsupportedError(UNIMPLEMENTED)

    def request_rollback(self, target: TargetRef) -> None:
        raise CapabilityUnsupportedError(UNIMPLEMENTED)

    def cancel_execution(self, target: TargetRef) -> None:
        raise CapabilityUnsupportedError(UNIMPLEMENTED)
