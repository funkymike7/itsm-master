"""Mock connector SDK contract. No PostgreSQL, no HTTP execute path."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "connectors"))

from _sdk.contract import (  # noqa: E402
    CAPABILITIES,
    CapabilityUnsupportedError,
    Connector,
    ExecutionDisabledError,
    TargetNotFoundError,
    TargetRef,
)
from _sdk.mock import EXECUTE_ENABLED, R0_TARGET_ID, R1_TARGET_ID, MockAdapter  # noqa: E402

FORBIDDEN_MODULES = frozenset(
    {
        "subprocess",
        "socket",
        "httpx",
        "requests",
        "docker",
        "paramiko",
        "ansible",
        "winrm",
        "asyncssh",
    }
)


@pytest.mark.unit
def test_mock_implements_full_contract() -> None:
    adapter: Connector = MockAdapter()
    discovered = adapter.discover_capabilities()
    assert discovered == list(CAPABILITIES)
    for name in CAPABILITIES:
        assert callable(getattr(adapter, name))
    assert adapter.test_connection() is True


@pytest.mark.unit
def test_r0_reads_do_not_mutate_and_r1_stays_degraded() -> None:
    adapter = MockAdapter()
    r0 = TargetRef(target_id=R0_TARGET_ID)
    before = adapter.collect_diagnostics(r0)
    assert before.status == "ready"
    assert before.mutated is False
    simulated = adapter.simulate(r0, "collect_diagnostics", {"target_id": R0_TARGET_ID})
    assert simulated.dry_run_supported is True
    assert simulated.mutated is False
    assert simulated.predicted.status == "ready"
    after = adapter.collect_diagnostics(r0)
    assert after == before

    r1 = TargetRef(target_id=R1_TARGET_ID)
    degraded = adapter.collect_diagnostics(r1)
    assert degraded.status == "degraded"
    adapter.simulate(r1, "collect_diagnostics", {"target_id": R1_TARGET_ID})
    assert adapter.collect_diagnostics(r1).status == "degraded"
    assert adapter.validate_outcome(r1).recovered is False


@pytest.mark.unit
def test_execute_is_compiled_out_even_if_flag_flipped() -> None:
    assert EXECUTE_ENABLED is False
    adapter = MockAdapter()
    assert adapter.execute_enabled is False
    adapter.execute_enabled = True
    with pytest.raises(ExecutionDisabledError) as disabled:
        adapter.execute_approved_action(capability="reboot", target_id=R0_TARGET_ID)
    problem = disabled.value.as_problem(instance="/executions")
    assert problem["code"] == "execution_disabled"
    assert problem["status"] == 403
    assert problem["type"] == "https://itsm.local/problems/execution-disabled"


@pytest.mark.unit
def test_unsupported_rollback_and_unknown_target_are_typed() -> None:
    adapter = MockAdapter()
    r0 = TargetRef(target_id=R0_TARGET_ID)
    with pytest.raises(CapabilityUnsupportedError) as rollback:
        adapter.request_rollback(r0)
    problem = rollback.value.as_problem()
    assert problem["code"] == "capability_unsupported"
    assert problem["status"] == 422
    with pytest.raises(CapabilityUnsupportedError):
        adapter.cancel_execution(r0)
    with pytest.raises(CapabilityUnsupportedError):
        adapter.simulate(r0, "execute_approved_action", {})
    with pytest.raises(TargetNotFoundError):
        adapter.collect_diagnostics(TargetRef(target_id="prod-host-1"))
    status = adapter.get_execution_status(r0)
    assert status.execute_enabled is False
    assert status.state == "disabled"


@pytest.mark.unit
def test_mock_source_has_no_host_or_network_clients() -> None:
    path = ROOT / "connectors/_sdk/mock.py"
    source = path.read_text(encoding="utf-8")
    assert "docker.sock" not in source
    assert "/var/run/docker" not in source
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint(FORBIDDEN_MODULES)
