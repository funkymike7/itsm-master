"""In-memory mock adapter. execute_approved_action is compiled out.

No subprocess, Docker socket, SSH/WinRM, Ansible, or network client.
Lab targets live in process memory. Reads do not mutate fixtures.
Gated execute requires a one-shot in-process ExecutionGrant from the
coordinator. Flipping EXECUTE_ENABLED is not authorization.
"""

from __future__ import annotations

import secrets
from copy import deepcopy
from typing import Any

from _sdk.contract import (
    CAPABILITIES,
    DEFAULT_TIMEOUT_SECONDS,
    LAB_ENVIRONMENT,
    R0_READ_CAPABILITIES,
    CapabilityUnsupportedError,
    Diagnostics,
    ExecutionDisabledError,
    ExecutionStatus,
    InvalidParameterError,
    OutcomeValidation,
    ParameterCheck,
    PreconditionCheck,
    PreconditionFailedError,
    RetryPolicy,
    SimulationResult,
    TargetMetadata,
    TargetNotFoundError,
    TargetRef,
)

EXECUTE_ENABLED = False
R0_TARGET_ID = "ci-lab-workload"
R1_TARGET_ID = "ci-lab-workload-r1"
LINUX_FAILURE_ID = "ci-lab-linux-failure"
WINDOWS_FAILURE_ID = "ci-lab-windows-failure"
K8S_PRESSURE_ID = "ci-lab-k8s-memory-pressure"


class ExecutionGrant:
    """One-shot in-process token. Direct SDK and LLM callers cannot mint this."""

    def __init__(self, *, target_id: str) -> None:
        self._token = secrets.token_hex(32)
        self._target_id = target_id
        self._consumed = False

    def consume(self, *, target_id: str) -> bool:
        if self._consumed or target_id != self._target_id:
            return False
        self._consumed = True
        return True
R0_TIMEOUT_SECONDS = DEFAULT_TIMEOUT_SECONDS
READ_RETRY = RetryPolicy(max_attempts=1)
EXECUTE_RETRY = RetryPolicy(max_attempts=0)

_SEED: dict[str, dict[str, Any]] = {
    R0_TARGET_ID: {
        "target_id": R0_TARGET_ID,
        "environment": LAB_ENVIRONMENT,
        "platform": "linux",
        "kind": "workload",
        "status": "ready",
        "memory_bytes": 268435456,
        "risk": "R0",
        "rollback_applicability": "not_applicable",
        "labels": {"template": "lab.linux.workload-status"},
        "events": (
            {"class": "info", "summary": "lab workload reporting ready"},
        ),
    },
    R1_TARGET_ID: {
        "target_id": R1_TARGET_ID,
        "environment": LAB_ENVIRONMENT,
        "platform": "linux",
        "kind": "workload",
        "status": "degraded",
        "memory_bytes": 67108864,
        "risk": "R1",
        "rollback_applicability": "unknown",
        "labels": {"template": "lab.linux.workload-r1-fixture"},
        "events": (
            {"class": "warning", "summary": "synthetic memory pressure (fixture)"},
        ),
    },
    LINUX_FAILURE_ID: {
        "target_id": LINUX_FAILURE_ID,
        "environment": LAB_ENVIRONMENT,
        "platform": "linux",
        "kind": "workload",
        "status": "degraded",
        "memory_bytes": 33554432,
        "risk": "R0",
        "rollback_applicability": "not_applicable",
        "labels": {"template": "lab.linux.simulated-failure"},
        "events": ({"class": "error", "summary": "simulated linux failure (fixture)"},),
    },
    WINDOWS_FAILURE_ID: {
        "target_id": WINDOWS_FAILURE_ID,
        "environment": LAB_ENVIRONMENT,
        "platform": "windows",
        "kind": "workload",
        "status": "degraded",
        "memory_bytes": 33554432,
        "risk": "R0",
        "rollback_applicability": "not_applicable",
        "labels": {"template": "lab.windows.simulated-failure"},
        "events": ({"class": "error", "summary": "simulated windows failure (fixture)"},),
    },
    K8S_PRESSURE_ID: {
        "target_id": K8S_PRESSURE_ID,
        "environment": LAB_ENVIRONMENT,
        "platform": "kubernetes",
        "kind": "workload",
        "status": "degraded",
        "memory_bytes": 8388608,
        "risk": "R0",
        "rollback_applicability": "not_applicable",
        "labels": {"template": "lab.k8s.memory-pressure"},
        "events": ({"class": "warning", "summary": "simulated k8s memory pressure"},),
    },
}


def _diagnostics(row: dict[str, Any], *, mutated: bool = False) -> Diagnostics:
    events = tuple(dict(item) for item in row["events"])
    return Diagnostics(
        target_id=str(row["target_id"]),
        status=str(row["status"]),
        memory_bytes=int(row["memory_bytes"]),
        events=events,
        mutated=mutated,
    )


class MockAdapter:
    """The only default adapter. Discover and read lab fixtures; execute stays off."""

    execute_enabled: bool = EXECUTE_ENABLED
    timeout_seconds: int = R0_TIMEOUT_SECONDS
    read_retry: RetryPolicy = READ_RETRY
    execute_retry: RetryPolicy = EXECUTE_RETRY

    def __init__(self, *, tenant_id: str | None = None) -> None:
        self.tenant_id = tenant_id
        self._targets: dict[str, dict[str, Any]] = deepcopy(_SEED)

    def discover_capabilities(self) -> list[str]:
        return list(CAPABILITIES)

    def test_connection(self) -> bool:
        return True

    def _row(self, target: TargetRef) -> dict[str, Any]:
        row = self._targets.get(target.target_id)
        if row is None:
            raise TargetNotFoundError(f"target {target.target_id} is not in the lab inventory")
        return row

    def _require_lab(self, target: TargetRef) -> None:
        environment = target.environment or LAB_ENVIRONMENT
        if environment != LAB_ENVIRONMENT:
            raise PreconditionFailedError(
                f"environment {environment} is not allowed; mock inventory is lab-only"
            )

    def get_target_metadata(self, target: TargetRef) -> TargetMetadata:
        self._require_lab(target)
        row = self._row(target)
        return TargetMetadata(
            target_id=str(row["target_id"]),
            environment=str(row["environment"]),
            platform=str(row["platform"]),
            kind=str(row["kind"]),
            labels=dict(row["labels"]),
        )

    def collect_diagnostics(self, target: TargetRef) -> Diagnostics:
        self._require_lab(target)
        return _diagnostics(self._row(target))

    def validate_parameters(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> ParameterCheck:
        errors: list[str] = []
        if capability not in CAPABILITIES:
            raise CapabilityUnsupportedError(f"capability {capability} is not in the contract")
        if capability == "execute_approved_action":
            raise ExecutionDisabledError("execute_approved_action is compiled out")
        if capability not in R0_READ_CAPABILITIES and capability != "test_connection":
            raise CapabilityUnsupportedError(
                f"capability {capability} is not available on the mock adapter"
            )
        params = parameters or {}
        target_id = params.get("target_id", target.target_id)
        if not target_id or not str(target_id).strip():
            errors.append("target_id is required")
        if params.get("environment") not in (None, "", LAB_ENVIRONMENT):
            errors.append("environment must be lab")
        return ParameterCheck(valid=not errors, errors=tuple(errors))

    def check_preconditions(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> PreconditionCheck:
        check = self.validate_parameters(target, capability, parameters)
        if not check.valid:
            raise InvalidParameterError("; ".join(check.errors))
        reasons: list[str] = []
        try:
            self._require_lab(target)
            self._row(target)
        except (PreconditionFailedError, TargetNotFoundError) as exc:
            reasons.append(str(exc))
        return PreconditionCheck(ok=not reasons, reasons=tuple(reasons))

    def simulate(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> SimulationResult:
        if capability == "execute_approved_action":
            raise CapabilityUnsupportedError(
                "dry-run is not available for execute_approved_action on this adapter"
            )
        if capability not in {"collect_diagnostics", "get_target_metadata", "validate_outcome"}:
            raise CapabilityUnsupportedError(
                f"simulate is not available for capability {capability}"
            )
        preconditions = self.check_preconditions(target, capability, parameters)
        if not preconditions.ok:
            raise PreconditionFailedError("; ".join(preconditions.reasons))
        predicted = self.collect_diagnostics(target)
        return SimulationResult(
            capability=capability,
            target_id=target.target_id,
            predicted=predicted,
            dry_run_supported=True,
            mutated=False,
        )

    def execute_approved_action(self, *args: Any, **kwargs: Any) -> Diagnostics:
        grant = kwargs.get("grant")
        target = kwargs.get("target")
        if target is None and args and isinstance(args[0], TargetRef):
            target = args[0]
        if not isinstance(grant, ExecutionGrant) or not isinstance(target, TargetRef):
            raise ExecutionDisabledError("execute_approved_action is compiled out")
        if not grant.consume(target_id=target.target_id):
            raise ExecutionDisabledError("execute_approved_action is compiled out")
        self._require_lab(target)
        row = self._row(target)
        if str(row.get("risk") or "") != "R1":
            raise PreconditionFailedError(
                "gated execute is only implemented for the R1 lab fixture"
            )
        row["status"] = "healthy"
        row["memory_bytes"] = 268435456
        row["events"] = (
            {"class": "info", "summary": "synthetic fixture recovered (lab mock)"},
        )
        return _diagnostics(row, mutated=True)

    def get_execution_status(self, target: TargetRef) -> ExecutionStatus:
        self._require_lab(target)
        self._row(target)
        return ExecutionStatus(
            target_id=target.target_id,
            state="disabled",
            execute_enabled=False,
            detail="Mock execute is compiled out; no job is running.",
        )

    def validate_outcome(self, target: TargetRef) -> OutcomeValidation:
        diagnostics = self.collect_diagnostics(target)
        recovered = diagnostics.status in {"ready", "healthy"}
        return OutcomeValidation(
            target_id=target.target_id,
            recovered=recovered,
            observations=diagnostics,
            independent=True,
        )

    def request_rollback(self, target: TargetRef) -> None:
        self._require_lab(target)
        row = self._row(target)
        applicability = str(row.get("rollback_applicability") or "unknown")
        raise CapabilityUnsupportedError(
            f"rollback is {applicability} for target {target.target_id}"
        )

    def cancel_execution(self, target: TargetRef) -> None:
        self._require_lab(target)
        self._row(target)
        raise CapabilityUnsupportedError(
            f"no cancellable execution exists for target {target.target_id}"
        )
