"""AWS mock adapter: §9 contract, SSM-shaped fixtures, execute compiled out."""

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
from aws.adapter import (  # noqa: E402
    AWS_OUTAGE_ID,
    AWS_WORKLOAD_ID,
    EXECUTE_ENABLED,
    SSM_ENDPOINTS,
    AwsAdapter,
    ConnectorUnavailableError,
)

FORBIDDEN_MODULES = frozenset(
    {
        "subprocess",
        "socket",
        "httpx",
        "requests",
        "docker",
        "boto3",
        "botocore",
        "aiobotocore",
    }
)

pytestmark = pytest.mark.unit


def test_aws_implements_full_contract() -> None:
    adapter: Connector = AwsAdapter()
    discovered = adapter.discover_capabilities()
    assert discovered == list(CAPABILITIES)
    for name in CAPABILITIES:
        assert callable(getattr(adapter, name))
    assert adapter.test_connection() is True
    assert adapter.timeout_seconds == 120
    assert adapter.read_retry.max_attempts == 1
    assert adapter.execute_retry.max_attempts == 0
    assert adapter.execute_enabled is False


def test_aws_workload_is_ready_and_not_mutated() -> None:
    adapter = AwsAdapter()
    target = TargetRef(target_id=AWS_WORKLOAD_ID)
    diagnostics = adapter.collect_diagnostics(target)
    assert diagnostics.status == "ready"
    assert diagnostics.mutated is False
    assert diagnostics.target_id == AWS_WORKLOAD_ID
    assert diagnostics.memory_bytes == 268435456
    summaries = " ".join(event["summary"] for event in diagnostics.events)
    for endpoint in SSM_ENDPOINTS:
        assert endpoint in summaries
    metadata = adapter.get_target_metadata(target)
    assert metadata.platform == "aws"
    assert adapter.validate_outcome(target).recovered is True
    simulated = adapter.simulate(
        target, "collect_diagnostics", {"target_id": AWS_WORKLOAD_ID}
    )
    assert simulated.mutated is False
    assert adapter.collect_diagnostics(target).mutated is False


def test_provider_outage_is_retryable_unavailable() -> None:
    adapter = AwsAdapter()
    target = TargetRef(target_id=AWS_OUTAGE_ID)
    with pytest.raises(ConnectorUnavailableError) as unavailable:
        adapter.collect_diagnostics(target)
    problem = unavailable.value.as_problem()
    assert problem["code"] == "connector_unavailable"
    assert problem["status"] == 503
    assert problem["retryable"] is True
    assert problem["type"] == "https://itsm.local/problems/connector-unavailable"


def test_execute_is_compiled_out() -> None:
    assert EXECUTE_ENABLED is False
    adapter = AwsAdapter()
    adapter.execute_enabled = True
    with pytest.raises(ExecutionDisabledError) as disabled:
        adapter.execute_approved_action(
            capability="reboot",
            target_id=AWS_WORKLOAD_ID,
            grant=object(),
        )
    problem = disabled.value.as_problem()
    assert problem["code"] == "execution_disabled"
    assert problem["status"] == 403


def test_capability_denied_bad_params_missing_target_and_non_lab() -> None:
    adapter = AwsAdapter()
    target = TargetRef(target_id=AWS_WORKLOAD_ID)
    with pytest.raises(CapabilityUnsupportedError):
        adapter.request_rollback(target)
    with pytest.raises(CapabilityUnsupportedError):
        adapter.cancel_execution(target)
    with pytest.raises(CapabilityUnsupportedError):
        adapter.simulate(target, "execute_approved_action", {})
    with pytest.raises(CapabilityUnsupportedError):
        adapter.validate_parameters(target, "shell", {})
    check = adapter.validate_parameters(
        target, "collect_diagnostics", {"target_id": "", "billing": True}
    )
    assert check.valid is False
    with pytest.raises(InvalidParameterError):
        adapter.check_preconditions(
            target, "collect_diagnostics", {"list_accounts": True}
        )
    with pytest.raises(TargetNotFoundError):
        adapter.collect_diagnostics(TargetRef(target_id="prod-account-1"))
    with pytest.raises(PreconditionFailedError):
        adapter.collect_diagnostics(
            TargetRef(target_id=AWS_WORKLOAD_ID, environment="prod")
        )
    status = adapter.get_execution_status(target)
    assert status.execute_enabled is False
    assert status.state == "disabled"


def test_aws_source_has_no_sdk() -> None:
    path = ROOT / "connectors/aws/adapter.py"
    source = path.read_text(encoding="utf-8")
    assert "docker.sock" not in source
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported.isdisjoint(FORBIDDEN_MODULES)
    assert "boto3" not in imported
    assert "botocore" not in imported
