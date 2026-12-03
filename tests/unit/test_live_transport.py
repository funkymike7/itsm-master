"""Fake live-read transport. No sockets. Host comes from labels.host only."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "connectors"))

from _sdk.contract import (  # noqa: E402
    CAPABILITIES,
    ConnectorUnavailableError,
    ExecutionDisabledError,
    TargetRef,
)
from _sdk.live import (  # noqa: E402
    HostNotAllowedError,
    LiveReadAdapter,
    fake_transport,
    inventory_host,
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
        "pywinrm",
        "boto3",
        "botocore",
        "kubernetes.client",
        "kubernetes.config",
        "azure.identity",
        "google.cloud",
        "ibm_db",
        "xmlservice",
    }
)

LAB_HOST = "lab-windows-01.lab.itsm.local"


@pytest.fixture(autouse=True)
def _reset_transport() -> None:
    fake_transport().reset()


@pytest.mark.unit
def test_inventory_host_uses_host_label_only() -> None:
    assert inventory_host({"host": LAB_HOST, "note": "host=evil.example"}) == LAB_HOST
    with pytest.raises(HostNotAllowedError):
        inventory_host({"hostname": LAB_HOST})
    with pytest.raises(HostNotAllowedError):
        inventory_host({"host": "http://169.254.169.254/latest/meta-data"})
    with pytest.raises(HostNotAllowedError):
        inventory_host({"host": "127.0.0.1"})
    with pytest.raises(HostNotAllowedError):
        inventory_host({"host": "169.254.169.254"})
    with pytest.raises(HostNotAllowedError):
        inventory_host({"host": "metadata.google.internal"})
    with pytest.raises(HostNotAllowedError):
        inventory_host({"host": "localhost"})
    with pytest.raises(HostNotAllowedError):
        inventory_host({"host": "user@lab-windows-01.lab.itsm.local"})


@pytest.mark.unit
def test_fake_transport_diagnostics_and_outage() -> None:
    adapter = LiveReadAdapter(platform="windows", credential="present")
    target = TargetRef(target_id="lab-win-1", host=LAB_HOST)
    diagnostics = adapter.collect_diagnostics(target)
    assert diagnostics.status == "ready"
    assert diagnostics.mutated is False
    assert LAB_HOST in diagnostics.events[0]["summary"]
    fake_transport().outages.add(LAB_HOST)
    with pytest.raises(ConnectorUnavailableError) as exc:
        adapter.collect_diagnostics(target)
    assert exc.value.code == "connector_unavailable"
    assert exc.value.retryable is True
    assert exc.value.http_status == 503


@pytest.mark.unit
def test_live_read_capabilities_execute_compiled_out() -> None:
    adapter = LiveReadAdapter(platform="linux", credential="present")
    target = TargetRef(target_id="lab-lnx-1", host="lab-linux-01.lab.itsm.local")
    assert adapter.discover_capabilities() == list(CAPABILITIES)
    assert adapter.test_connection() is True
    assert adapter.get_target_metadata(target).labels["host"] == "lab-linux-01.lab.itsm.local"
    assert adapter.get_execution_status(target).execute_enabled is False
    outcome = adapter.validate_outcome(target)
    assert outcome.observations.mutated is False
    with pytest.raises(ExecutionDisabledError):
        adapter.execute_approved_action(target)
    with pytest.raises(ExecutionDisabledError):
        adapter.request_rollback(target)
    with pytest.raises(ExecutionDisabledError):
        adapter.cancel_execution(target)


@pytest.mark.unit
def test_live_module_has_no_network_imports() -> None:
    source = (ROOT / "connectors" / "_sdk" / "live.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
            imported.add(node.module)
    assert imported.isdisjoint(FORBIDDEN_MODULES)
    assert "import socket" not in source
    assert "import winrm" not in source
    assert "import boto3" not in source
