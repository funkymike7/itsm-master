"""Coordinator grant is required; mock has no host/network clients."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "connectors"))

from _sdk.contract import ExecutionDisabledError, TargetRef  # noqa: E402
from _sdk.mock import (  # noqa: E402
    EXECUTE_ENABLED,
    R0_TARGET_ID,
    R1_TARGET_ID,
    ExecutionGrant,
    MockAdapter,
)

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
        "openai",
    }
)

pytestmark = pytest.mark.unit


def test_direct_execute_stays_disabled_without_grant() -> None:
    assert EXECUTE_ENABLED is False
    adapter = MockAdapter()
    adapter.execute_enabled = True
    with pytest.raises(ExecutionDisabledError):
        adapter.execute_approved_action(capability="reboot", target_id=R0_TARGET_ID)
    with pytest.raises(ExecutionDisabledError):
        adapter.execute_approved_action(
            TargetRef(target_id=R1_TARGET_ID),
            grant=object(),
        )


def test_grant_flips_r1_fixture_once() -> None:
    adapter = MockAdapter()
    target = TargetRef(target_id=R1_TARGET_ID)
    assert adapter.collect_diagnostics(target).status == "degraded"
    grant = ExecutionGrant(target_id=R1_TARGET_ID)
    result = adapter.execute_approved_action(target, grant=grant)
    assert result.mutated is True
    assert result.status == "healthy"
    with pytest.raises(ExecutionDisabledError):
        adapter.execute_approved_action(target, grant=grant)


def test_runner_and_mock_have_no_egress_clients() -> None:
    for relative in (
        "connectors/_sdk/mock.py",
        "apps/api/src/itsm_api/modules/execution/runner.py",
        "apps/api/src/itsm_api/modules/execution/service.py",
    ):
        path = ROOT / relative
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
        assert imported.isdisjoint(FORBIDDEN_MODULES), relative
