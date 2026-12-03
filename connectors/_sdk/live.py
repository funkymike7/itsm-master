"""Gated R0 live-read. Fake transport by default. No sockets or SDKs.

Inventory host comes from labels.host only. Other labels cannot retarget.
Execute, rollback, and cancel stay compiled out.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Any

from _sdk.contract import (
    CAPABILITIES,
    DEFAULT_TIMEOUT_SECONDS,
    LAB_ENVIRONMENT,
    CapabilityUnsupportedError,
    ConnectorUnavailableError,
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
    TargetRef,
)

EXECUTE_ENABLED = False
READ_RETRY = RetryPolicy(max_attempts=1, retryable_codes=("connector_unavailable",))
EXECUTE_RETRY = RetryPolicy(max_attempts=0)

_HOST_RE = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)
_BLOCKED_HOSTS = frozenset(
    {
        "localhost",
        "metadata.google.internal",
        "metadata.google.com",
        "instance-data",
        "metadata",
    }
)
_BLOCKED_FRAGMENTS = ("://", "/", "\\", "@", " ", "\n", "\t", "%", "?", "#", "[", "]")
_EVENTS = {
    "windows": "Get-ITSMServiceStatus",
    "linux": "journalctl.Get-ITSMUnitStatus",
    "kubernetes": "kubelet.Get-ITSMNodeStatus",
    "aws": "ssm.Get-ITSMInstanceStatus",
    "ibmi": "XMLSERVICE.Get-ITSMJobStatus",
    "mock": "lab.Get-ITSMReadStatus",
}


class HostNotAllowedError(ValueError):
    """Inventory host failed SSRF / allowlist checks."""

    code = "target_not_allowed"
    http_status = 403
    title = "Forbidden"


def inventory_host(labels: Any) -> str:
    """Return labels.host after SSRF checks. Other label keys cannot retarget."""
    if not isinstance(labels, dict):
        raise HostNotAllowedError("inventory host is required for live_read")
    raw = labels.get("host")
    if not isinstance(raw, str):
        raise HostNotAllowedError("inventory host is required for live_read")
    host = raw.strip().lower()
    if not host:
        raise HostNotAllowedError("inventory host is required for live_read")
    if any(fragment in host for fragment in _BLOCKED_FRAGMENTS):
        raise HostNotAllowedError("inventory host is not allowed")
    if host in _BLOCKED_HOSTS or host.endswith(".localhost"):
        raise HostNotAllowedError("inventory host is not allowed")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise HostNotAllowedError("inventory host is not allowed")
    if not _HOST_RE.fullmatch(host):
        raise HostNotAllowedError("inventory host is not allowed")
    return host


class FakeTransport:
    """In-process live-read stand-in. No sockets, subprocesses, or cloud SDKs."""

    def __init__(self) -> None:
        self.outages: set[str] = set()
        self.calls: list[str] = []

    def reset(self) -> None:
        self.outages.clear()
        self.calls.clear()

    def _ensure_up(self, key: str) -> None:
        if key in self.outages:
            raise ConnectorUnavailableError("provider outage")

    def test_connection(self, *, host: str | None = None) -> bool:
        if host:
            self._ensure_up(host)
        self.calls.append("test_connection")
        return True

    def collect_diagnostics(self, *, host: str, target_id: str, platform: str) -> Diagnostics:
        self._ensure_up(host)
        self._ensure_up(target_id)
        self.calls.append(f"collect_diagnostics:{host}")
        event = _EVENTS.get(platform, _EVENTS["mock"])
        return Diagnostics(
            target_id=target_id,
            status="ready",
            memory_bytes=268435456,
            events=({"class": "info", "summary": f"{event} live-read ok host={host}"},),
            mutated=False,
        )


_TRANSPORT = FakeTransport()


def fake_transport() -> FakeTransport:
    return _TRANSPORT


class LiveReadAdapter:
    """R0 live-read against an allowlisted inventory host. Execute stays off."""

    execute_enabled: bool = EXECUTE_ENABLED
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    read_retry: RetryPolicy = READ_RETRY
    execute_retry: RetryPolicy = EXECUTE_RETRY

    def __init__(
        self,
        *,
        platform: str,
        credential: str | None = None,
        transport: FakeTransport | None = None,
    ) -> None:
        self.platform = platform
        del credential  # resolved by the API; never logged or forwarded
        self.transport = transport or fake_transport()

    def discover_capabilities(self) -> list[str]:
        return list(CAPABILITIES)

    def test_connection(self) -> bool:
        return bool(self.transport.test_connection())

    def _require_lab(self, target: TargetRef) -> None:
        environment = target.environment or LAB_ENVIRONMENT
        if environment != LAB_ENVIRONMENT:
            raise PreconditionFailedError(
                f"environment {environment} is not allowed; live-read is lab-only"
            )

    def _host(self, target: TargetRef) -> str:
        if target.host:
            return inventory_host({"host": target.host})
        raise HostNotAllowedError("inventory host is required for live_read")

    def get_target_metadata(self, target: TargetRef) -> TargetMetadata:
        self._require_lab(target)
        host = self._host(target)
        return TargetMetadata(
            target_id=target.target_id,
            environment=LAB_ENVIRONMENT,
            platform=self.platform,
            kind="workload",
            labels={"host": host, "mode": "live_read"},
        )

    def collect_diagnostics(self, target: TargetRef) -> Diagnostics:
        self._require_lab(target)
        host = self._host(target)
        return self.transport.collect_diagnostics(
            host=host, target_id=target.target_id, platform=self.platform
        )

    def validate_parameters(
        self, target: TargetRef, capability: str, parameters: dict[str, Any]
    ) -> ParameterCheck:
        errors: list[str] = []
        if capability not in CAPABILITIES:
            errors.append(f"unknown capability {capability}")
        if not target.target_id or not str(target.target_id).strip():
            errors.append("target_id is required")
        if parameters.get("environment") not in (None, "", LAB_ENVIRONMENT):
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
            self._host(target)
        except (PreconditionFailedError, HostNotAllowedError) as exc:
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
        raise ExecutionDisabledError("execute_approved_action is compiled out")

    def get_execution_status(self, target: TargetRef) -> ExecutionStatus:
        self._require_lab(target)
        self._host(target)
        return ExecutionStatus(
            target_id=target.target_id,
            state="idle",
            execute_enabled=False,
            detail="live execute is compiled out",
        )

    def validate_outcome(self, target: TargetRef) -> OutcomeValidation:
        observations = self.collect_diagnostics(target)
        return OutcomeValidation(
            target_id=target.target_id,
            recovered=observations.status == "ready",
            observations=observations,
            independent=True,
        )

    def request_rollback(self, target: TargetRef) -> None:
        raise ExecutionDisabledError("request_rollback is compiled out")

    def cancel_execution(self, target: TargetRef) -> None:
        raise ExecutionDisabledError("cancel_execution is compiled out")
