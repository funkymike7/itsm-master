"""Azure/GCP/OCI mocks: honest capability errors, no SDKs."""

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
    ExecutionDisabledError,
    TargetRef,
)
from azure.adapter import AzureAdapter  # noqa: E402
from gcp.adapter import GcpAdapter  # noqa: E402
from oci.adapter import OciAdapter  # noqa: E402

FORBIDDEN_MODULES = frozenset(
    {
        "subprocess",
        "socket",
        "httpx",
        "requests",
        "docker",
        "boto3",
        "botocore",
        "azure.identity",
        "azure.mgmt",
        "google.cloud",
        "google.auth",
        "oci",
    }
)

FAMILIES = (
    ("azure", AzureAdapter, ROOT / "connectors/azure/adapter.py"),
    ("gcp", GcpAdapter, ROOT / "connectors/gcp/adapter.py"),
    ("oci", OciAdapter, ROOT / "connectors/oci/adapter.py"),
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(("family", "cls", "path"), FAMILIES)
def test_unimplemented_family_is_honest(family: str, cls: type, path: Path) -> None:
    adapter = cls()
    assert adapter.discover_capabilities() == list(CAPABILITIES)
    for name in CAPABILITIES:
        assert callable(getattr(adapter, name))
    assert adapter.test_connection() is True
    target = TargetRef(target_id=f"ci-lab-{family}-stub")
    with pytest.raises(CapabilityUnsupportedError) as unsupported:
        adapter.collect_diagnostics(target)
    problem = unsupported.value.as_problem()
    assert problem["code"] == "capability_unsupported"
    assert problem["status"] == 422
    assert "D48" in str(unsupported.value)
    with pytest.raises(CapabilityUnsupportedError):
        adapter.get_target_metadata(target)
    with pytest.raises(ExecutionDisabledError):
        adapter.execute_approved_action(grant=object())
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
            imported.add(node.module)
    assert imported.isdisjoint(FORBIDDEN_MODULES)


def test_default_deps_have_no_cloud_sdks() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    forbidden = ("boto3", "botocore", "azure-identity", "azure-mgmt", "google-cloud", "oci-sdk")
    for name in forbidden:
        assert name not in pyproject
        assert f'name = "{name}"' not in lock
