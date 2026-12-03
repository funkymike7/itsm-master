"""In-memory Kubernetes mock. Scoped API-shaped diagnostics. Execute compiled out.

No cluster, kubeconfig, Kubernetes client, Docker socket, or network.
"""

from __future__ import annotations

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
K8S_PRESSURE_ID = "ci-lab-k8s-memory-pressure"
SCOPED_API = (
    "core.v1.pods.status",
    "core.v1.events.list",
    "metrics.k8s.io.pods",
)
READ_RETRY = RetryPolicy(max_attempts=1)
EXECUTE_RETRY = RetryPolicy(max_attempts=0)

_SEED: dict[str, dict[str, Any]] = {
    K8S_PRESSURE_ID: {
        "target_id": K8S_PRESSURE_ID,
        "environment": LAB_ENVIRONMENT,
        "platform": "kubernetes",
        "kind": "workload",
        "status": "degraded",
        "memory_bytes": 8388608,
        "risk": "R0",
        "rollback_applicability": "not_applicable",
        "labels": {
            "template": "lab.k8s.memory-pressure",
            "scoped_api": ",".join(SCOPED_API),
        },
        "events": (
            {
                "class": "warning",
                "summary": "scoped API core.v1.pods.status: itsm-lab/ci-workload memory pressure",
            },
            {
                "class": "warning",
                "summary": "scoped API core.v1.events.list: Evicted reason=memory.available",
            },
            {
                "class": "warning",
                "summary": "scoped API metrics.k8s.io.pods: working set 8MiB (pressure)",
            },
        ),
    }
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


class KubernetesAdapter:
    """Scoped-API Kubernetes mock. Reads in-memory fixtures; execute stays off."""

    execute_enabled: bool = EXECUTE_ENABLED
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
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
            raise TargetNotFoundError(
                f"target {target.target_id} is not in the Kubernetes lab inventory"
            )
        return row

    def _require_lab(self, target: TargetRef) -> None:
        environment = target.environment or LAB_ENVIRONMENT
        if environment != LAB_ENVIRONMENT:
            raise PreconditionFailedError(
                f"environment {environment} is not allowed; Kubernetes mock is lab-only"
            )

    def get_target_metadata(self, target: TargetRef) -> TargetMetadata:
        self._require_lab(target)
        row = self._row(target)
        return TargetMetadata(
            target_id=str(row["target_id"]),
            environment=str(row["environment"]),
            platform="kubernetes",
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
            raise CapabilityUnsupportedError(
                f"capability {capability} is not in the contract"
            )
        if capability == "execute_approved_action":
            raise ExecutionDisabledError("execute_approved_action is compiled out")
        if capability not in R0_READ_CAPABILITIES and capability != "test_connection":
            raise CapabilityUnsupportedError(
                f"capability {capability} is not available on the Kubernetes mock"
            )
        params = parameters or {}
        api_group = str(params.get("api_group") or params.get("group") or "")
        if "openshift" in api_group.lower() or params.get("openshift"):
            raise CapabilityUnsupportedError(
                "OpenShift-specific APIs are not available on the Kubernetes mock"
            )
        if (
            params.get("command")
            or params.get("script")
            or params.get("kubectl")
            or params.get("manifest")
        ):
            errors.append("arbitrary command/script/kubectl/manifest is not a scoped API")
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
                "dry-run is not available for execute_approved_action on Kubernetes"
            )
        if capability not in {
            "collect_diagnostics",
            "get_target_metadata",
            "validate_outcome",
        }:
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

    def execute_approved_action(self, *args: Any, **kwargs: Any) -> None:
        raise ExecutionDisabledError("execute_approved_action is compiled out")

    def get_execution_status(self, target: TargetRef) -> ExecutionStatus:
        self._require_lab(target)
        self._row(target)
        return ExecutionStatus(
            target_id=target.target_id,
            state="disabled",
            execute_enabled=False,
            detail="Kubernetes mock execute is compiled out; no cluster job is running.",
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
