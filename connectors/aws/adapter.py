"""In-memory AWS mock. SSM-shaped diagnostics. Execute compiled out.

No boto3, botocore, billing APIs, account-wide lists, or live AWS calls.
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
    ConnectorError,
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
AWS_WORKLOAD_ID = "ci-lab-aws-workload"
AWS_OUTAGE_ID = "ci-lab-aws-outage"
SSM_ENDPOINTS = (
    "ssm.Get-ITSMInstanceStatus",
    "ssm.Get-ITSMPingStatus",
    "ssm.Get-ITSMWorkingSet",
)
READ_RETRY = RetryPolicy(max_attempts=1, retryable_codes=("connector_unavailable",))
EXECUTE_RETRY = RetryPolicy(max_attempts=0)


class ConnectorUnavailableError(ConnectorError):
    """Live transport is absent. Mapped to RFC 9457 503."""

    code = "connector_unavailable"
    http_status = 503
    retryable = True
    title = "Connector unavailable"


_SEED: dict[str, dict[str, Any]] = {
    AWS_WORKLOAD_ID: {
        "target_id": AWS_WORKLOAD_ID,
        "environment": LAB_ENVIRONMENT,
        "platform": "aws",
        "kind": "workload",
        "status": "ready",
        "memory_bytes": 268435456,
        "risk": "R0",
        "rollback_applicability": "not_applicable",
        "outage": False,
        "labels": {
            "template": "lab.aws.workload-status",
            "ssm_endpoints": ",".join(SSM_ENDPOINTS),
        },
        "events": (
            {
                "class": "info",
                "summary": "ssm.Get-ITSMInstanceStatus: i-labworkload state=running",
            },
            {
                "class": "info",
                "summary": "ssm.Get-ITSMPingStatus: Online",
            },
            {
                "class": "info",
                "summary": "ssm.Get-ITSMWorkingSet: 256MiB ready",
            },
        ),
    },
    AWS_OUTAGE_ID: {
        "target_id": AWS_OUTAGE_ID,
        "environment": LAB_ENVIRONMENT,
        "platform": "aws",
        "kind": "workload",
        "status": "unavailable",
        "memory_bytes": 0,
        "risk": "R0",
        "rollback_applicability": "not_applicable",
        "outage": True,
        "labels": {"template": "lab.aws.provider-outage"},
        "events": (),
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


class AwsAdapter:
    """SSM-shaped AWS mock. Reads in-memory fixtures; execute stays off."""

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
                f"target {target.target_id} is not in the AWS lab inventory"
            )
        return row

    def _require_lab(self, target: TargetRef) -> None:
        environment = target.environment or LAB_ENVIRONMENT
        if environment != LAB_ENVIRONMENT:
            raise PreconditionFailedError(
                f"environment {environment} is not allowed; AWS mock is lab-only"
            )

    def get_target_metadata(self, target: TargetRef) -> TargetMetadata:
        self._require_lab(target)
        row = self._row(target)
        if row.get("outage"):
            raise ConnectorUnavailableError(
                "AWS live transport is not present; provider-outage fixture"
            )
        return TargetMetadata(
            target_id=str(row["target_id"]),
            environment=str(row["environment"]),
            platform="aws",
            kind=str(row["kind"]),
            labels=dict(row["labels"]),
        )

    def collect_diagnostics(self, target: TargetRef) -> Diagnostics:
        self._require_lab(target)
        row = self._row(target)
        if row.get("outage"):
            raise ConnectorUnavailableError(
                "AWS live transport is not present; provider-outage fixture"
            )
        return _diagnostics(row)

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
                f"capability {capability} is not available on the AWS mock"
            )
        params = parameters or {}
        billed = ("billing", "cost", "list_accounts", "organizations")
        if any(params.get(key) for key in billed):
            errors.append("billing and account-wide list APIs are not available")
        if params.get("command") or params.get("script"):
            errors.append("arbitrary command/script is not an SSM endpoint")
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
            row = self._row(target)
            if row.get("outage"):
                raise ConnectorUnavailableError(
                    "AWS live transport is not present; provider-outage fixture"
                )
        except (PreconditionFailedError, TargetNotFoundError) as exc:
            reasons.append(str(exc))
        return PreconditionCheck(ok=not reasons, reasons=tuple(reasons))

    def simulate(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> SimulationResult:
        if capability == "execute_approved_action":
            raise CapabilityUnsupportedError(
                "dry-run is not available for execute_approved_action on AWS"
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
            detail="AWS mock execute is compiled out; no SSM job is running.",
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
