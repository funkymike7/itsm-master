"""In-process mock lab runner. Zero egress. No LLM. Lab fixtures only."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Any
from uuid import UUID

from itsm_api.modules.execution.types import (
    EXECUTE_CAPABILITY,
    READ_CAPABILITIES,
    RECOVERED_STATUSES,
    RunnerUnavailableError,
    TargetNotAllowedError,
)

RUNNER_AVAILABLE = True
_ADAPTERS: dict[str, Any] = {}
_LOCKS: dict[str, threading.Lock] = {}
_GUARD = threading.Lock()


def _ensure_sdk_path() -> None:
    here = Path(__file__).resolve()
    for parent in (here, *here.parents):
        candidate = parent / "connectors"
        if (candidate / "_sdk" / "mock.py").is_file():
            path = str(candidate)
            if path not in sys.path:
                sys.path.insert(0, path)
            return
    raise RunnerUnavailableError("connectors/_sdk is not on disk")


def _sdk():
    _ensure_sdk_path()
    from _sdk.contract import TargetRef
    from _sdk.mock import (
        R0_TARGET_ID,
        R1_TARGET_ID,
        ExecutionGrant,
        MockAdapter,
    )

    return TargetRef, ExecutionGrant, MockAdapter, R0_TARGET_ID, R1_TARGET_ID


def lab_targets() -> dict[str, str]:
    _, _, _, r0, r1 = _sdk()
    return {r0: "R0", r1: "R1"}


def runner_available() -> bool:
    return bool(RUNNER_AVAILABLE)


def reset_lab_fixtures() -> None:
    with _GUARD:
        _ADAPTERS.clear()
        _LOCKS.clear()


def _adapter(tenant_id: UUID):
    _, _, mock_cls, _, _ = _sdk()
    key = str(tenant_id)
    with _GUARD:
        adapter = _ADAPTERS.get(key)
        if adapter is None:
            adapter = mock_cls(tenant_id=key)
            _ADAPTERS[key] = adapter
        return adapter


def _lock(tenant_id: UUID, target_id: str) -> threading.Lock:
    key = f"{tenant_id}:{target_id}"
    with _GUARD:
        lock = _LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _LOCKS[key] = lock
        return lock


def _as_dict(diagnostics: Any) -> dict[str, Any]:
    return {
        "target_id": diagnostics.target_id,
        "status": diagnostics.status,
        "memory_bytes": diagnostics.memory_bytes,
        "events": [dict(item) for item in diagnostics.events],
        "mutated": bool(diagnostics.mutated),
    }


def run_lab(
    *,
    tenant_id: UUID,
    risk: str,
    target_id: str,
    capability: str,
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not runner_available():
        raise RunnerUnavailableError("isolated lab runner is unavailable")
    allowed = lab_targets()
    expected_risk = allowed.get(target_id)
    if expected_risk is None or expected_risk != risk:
        raise TargetNotAllowedError("target is not a predefined lab fixture")
    target_cls, grant_cls, _, _, _ = _sdk()
    adapter = _adapter(tenant_id)
    target = target_cls(target_id=target_id, environment="lab", tenant_id=str(tenant_id))
    params = dict(parameters or {})
    lock = _lock(tenant_id, target_id)
    acquired = lock.acquire(blocking=False)
    if not acquired:
        raise RunnerUnavailableError("lab target concurrency cap is 1")
    try:
        if risk == "R0":
            if capability not in READ_CAPABILITIES:
                raise TargetNotAllowedError("R0 executions are read-only diagnostics")
            diagnostics = adapter.collect_diagnostics(target)
            return _as_dict(diagnostics)
        grant = grant_cls(target_id=target_id)
        diagnostics = adapter.execute_approved_action(
            target, grant=grant, parameters=params, capability=EXECUTE_CAPABILITY
        )
        return _as_dict(diagnostics)
    finally:
        lock.release()


def validate_lab(*, tenant_id: UUID, target_id: str) -> dict[str, Any]:
    if not runner_available():
        raise RunnerUnavailableError("isolated lab runner is unavailable")
    target_cls, _, _, _, _ = _sdk()
    adapter = _adapter(tenant_id)
    target = target_cls(target_id=target_id, environment="lab", tenant_id=str(tenant_id))
    outcome = adapter.validate_outcome(target)
    status = str(outcome.observations.status)
    recovered = bool(outcome.recovered) or status in RECOVERED_STATUSES
    return {
        "target_id": outcome.target_id,
        "recovered": recovered,
        "independent": bool(outcome.independent),
        "observations": _as_dict(outcome.observations),
    }


def set_fixture_status(tenant_id: UUID, target_id: str, status: str) -> None:
    adapter = _adapter(tenant_id)
    row = adapter._targets.get(target_id)
    if row is None:
        raise TargetNotAllowedError("target is not a predefined lab fixture")
    row["status"] = status


def simulated_failure_ids() -> tuple[str, str, str]:
    _ensure_sdk_path()
    from _sdk.mock import K8S_PRESSURE_ID, LINUX_FAILURE_ID, WINDOWS_FAILURE_ID

    return LINUX_FAILURE_ID, WINDOWS_FAILURE_ID, K8S_PRESSURE_ID
