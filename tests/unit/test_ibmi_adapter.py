"""IBM i mock adapter: §9 contract, XMLSERVICE-shaped fixtures, execute compiled out."""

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
    InvalidParameterError,
    PreconditionFailedError,
    TargetNotFoundError,
    TargetRef,
)
from ibmi.adapter import (  # noqa: E402
    EXECUTE_ENABLED,
    IBMI_FAILURE_ID,
    XMLSERVICE_ENDPOINTS,
    IbmiAdapter,
)

FORBIDDEN_MODULES = frozenset(
    {
        "subprocess",
        "socket",
        "httpx",
        "requests",
        "docker",
        "ibm_db",
        "ibm_db_dbi",
        "pyodbc",
        "tn5250",
        "xmlservice",
    }
)

pytestmark = pytest.mark.unit


def test_ibmi_implements_full_contract() -> None:
    adapter: Connector = IbmiAdapter()
    discovered = adapter.discover_capabilities()
    assert discovered == list(CAPABILITIES)
    for name in CAPABILITIES:
        assert callable(getattr(adapter, name))
    assert adapter.test_connection() is True
    assert adapter.timeout_seconds == 120
    assert adapter.read_retry.max_attempts == 1
    assert adapter.execute_retry.max_attempts == 0
    assert adapter.execute_enabled is False


def test_ibmi_failure_fixture_is_degraded_and_not_mutated() -> None:
    adapter = IbmiAdapter()
    target = TargetRef(target_id=IBMI_FAILURE_ID)
    diagnostics = adapter.collect_diagnostics(target)
    assert diagnostics.status == "degraded"
    assert diagnostics.mutated is False
    assert diagnostics.target_id == IBMI_FAILURE_ID
    summaries = " ".join(event["summary"] for event in diagnostics.events)
    for endpoint in XMLSERVICE_ENDPOINTS:
        assert endpoint in summaries
    metadata = adapter.get_target_metadata(target)
    assert metadata.platform == "ibmi"
    assert "XMLSERVICE.Get-ITSMJobStatus" in metadata.labels["xmlservice_endpoints"]
    assert adapter.validate_outcome(target).recovered is False
    simulated = adapter.simulate(
        target, "collect_diagnostics", {"target_id": IBMI_FAILURE_ID}
    )
    assert simulated.mutated is False
    assert adapter.collect_diagnostics(target).mutated is False


def test_execute_is_compiled_out() -> None:
    assert EXECUTE_ENABLED is False
    adapter = IbmiAdapter()
    adapter.execute_enabled = True
    with pytest.raises(ExecutionDisabledError) as disabled:
        adapter.execute_approved_action(
            capability="reboot",
            target_id=IBMI_FAILURE_ID,
            grant=object(),
        )
    problem = disabled.value.as_problem()
    assert problem["code"] == "execution_disabled"
    assert problem["status"] == 403
    assert problem["type"] == "https://itsm.local/problems/execution-disabled"


def test_capability_denied_bad_params_missing_target_and_non_lab() -> None:
    adapter = IbmiAdapter()
    target = TargetRef(target_id=IBMI_FAILURE_ID)
    with pytest.raises(CapabilityUnsupportedError):
        adapter.request_rollback(target)
    with pytest.raises(CapabilityUnsupportedError):
        adapter.cancel_execution(target)
    with pytest.raises(CapabilityUnsupportedError):
        adapter.simulate(target, "execute_approved_action", {})
    with pytest.raises(CapabilityUnsupportedError):
        adapter.validate_parameters(target, "shell", {})
    check = adapter.validate_parameters(
        target, "collect_diagnostics", {"target_id": "", "cl": "WRKACTJOB"}
    )
    assert check.valid is False
    with pytest.raises(InvalidParameterError):
        adapter.check_preconditions(
            target, "collect_diagnostics", {"xmlservice": "<xml>"}
        )
    with pytest.raises(TargetNotFoundError):
        adapter.collect_diagnostics(TargetRef(target_id="prod-ibmi-1"))
    with pytest.raises(PreconditionFailedError):
        adapter.collect_diagnostics(
            TargetRef(target_id=IBMI_FAILURE_ID, environment="prod")
        )
    status = adapter.get_execution_status(target)
    assert status.execute_enabled is False
    assert status.state == "disabled"


def test_ibmi_source_has_no_xmlservice_client_or_password() -> None:
    path = ROOT / "connectors/ibmi/adapter.py"
    source = path.read_text(encoding="utf-8")
    assert "docker.sock" not in source
    assert "password=" not in source.lower()
    assert "secret=" not in source.lower()
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported.isdisjoint(FORBIDDEN_MODULES)
    assert "ibm_db" not in imported
    assert "subprocess" not in imported
