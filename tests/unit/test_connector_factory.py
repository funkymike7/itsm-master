"""In-process adapter factory. No live IO."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "connectors"))

from _sdk.contract import CapabilityUnsupportedError  # noqa: E402
from _sdk.factory import get_adapter  # noqa: E402
from _sdk.live import LiveReadAdapter  # noqa: E402
from _sdk.mock import EXECUTE_ENABLED, MockAdapter  # noqa: E402
from aws.adapter import AwsAdapter  # noqa: E402
from aws.live import AwsLiveAdapter  # noqa: E402
from azure.adapter import AzureAdapter  # noqa: E402
from gcp.adapter import GcpAdapter  # noqa: E402
from ibmi.adapter import IbmiAdapter  # noqa: E402
from ibmi.live import IbmiLiveAdapter  # noqa: E402
from kubernetes.adapter import KubernetesAdapter  # noqa: E402
from kubernetes.live import KubernetesLiveAdapter  # noqa: E402
from linux.adapter import LinuxAdapter  # noqa: E402
from linux.live import LinuxLiveAdapter  # noqa: E402
from oci.adapter import OciAdapter  # noqa: E402
from windows.adapter import WindowsAdapter  # noqa: E402
from windows.live import WindowsLiveAdapter  # noqa: E402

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
        "powershell",
        "boto3",
        "botocore",
        "kubernetes.client",
        "kubernetes.config",
        "azure.identity",
        "azure.mgmt",
        "google.cloud",
        "google.auth",
        "ibm_db",
        "xmlservice",
    }
)


@pytest.mark.unit
def test_mock_mode_returns_in_process_adapter() -> None:
    adapter = get_adapter(platform="mock", mode="mock")
    assert isinstance(adapter, MockAdapter)
    assert adapter.test_connection() is True
    assert EXECUTE_ENABLED is False


@pytest.mark.unit
def test_windows_mock_is_registered() -> None:
    adapter = get_adapter(platform="windows", mode="mock")
    assert isinstance(adapter, WindowsAdapter)
    assert adapter.test_connection() is True


@pytest.mark.unit
def test_linux_mock_is_registered() -> None:
    adapter = get_adapter(platform="linux", mode="mock")
    assert isinstance(adapter, LinuxAdapter)
    assert adapter.test_connection() is True


@pytest.mark.unit
def test_kubernetes_mock_is_registered() -> None:
    adapter = get_adapter(platform="kubernetes", mode="mock")
    assert isinstance(adapter, KubernetesAdapter)
    assert adapter.test_connection() is True


@pytest.mark.unit
def test_cloud_mocks_are_registered() -> None:
    aws = get_adapter(platform="aws", mode="mock")
    assert isinstance(aws, AwsAdapter)
    assert aws.test_connection() is True
    azure = get_adapter(platform="azure", mode="mock")
    assert isinstance(azure, AzureAdapter)
    gcp = get_adapter(platform="gcp", mode="mock")
    assert isinstance(gcp, GcpAdapter)
    oci = get_adapter(platform="oci", mode="mock")
    assert isinstance(oci, OciAdapter)


@pytest.mark.unit
def test_ibmi_mock_is_registered() -> None:
    adapter = get_adapter(platform="ibmi", mode="mock")
    assert isinstance(adapter, IbmiAdapter)
    assert adapter.test_connection() is True


@pytest.mark.unit
def test_unknown_platform_and_unsupported_live_families() -> None:
    with pytest.raises(CapabilityUnsupportedError):
        get_adapter(platform="vmware", mode="mock")
    with pytest.raises(CapabilityUnsupportedError):
        get_adapter(platform="azure", mode="live_read")
    with pytest.raises(CapabilityUnsupportedError):
        get_adapter(platform="gcp", mode="live_read")
    with pytest.raises(CapabilityUnsupportedError):
        get_adapter(platform="oci", mode="live_read")
    with pytest.raises(CapabilityUnsupportedError):
        get_adapter(platform="vmware", mode="live_read")


@pytest.mark.unit
def test_live_read_factory_returns_fake_adapters() -> None:
    windows = get_adapter(platform="windows", mode="live_read")
    assert isinstance(windows, WindowsLiveAdapter)
    assert isinstance(windows, LiveReadAdapter)
    assert get_adapter(platform="linux", mode="live_read").__class__ is LinuxLiveAdapter
    assert get_adapter(platform="kubernetes", mode="live_read").__class__ is KubernetesLiveAdapter
    assert get_adapter(platform="aws", mode="live_read").__class__ is AwsLiveAdapter
    assert get_adapter(platform="ibmi", mode="live_read").__class__ is IbmiLiveAdapter
    mock = get_adapter(platform="mock", mode="live_read")
    assert isinstance(mock, LiveReadAdapter)


@pytest.mark.unit
def test_factory_module_has_no_network_imports() -> None:
    source = (ROOT / "connectors" / "_sdk" / "factory.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
            imported.add(node.module)
    assert imported.isdisjoint(FORBIDDEN_MODULES)
    assert "aws.adapter" in imported
    assert "azure.adapter" in imported
    assert "gcp.adapter" in imported
    assert "oci.adapter" in imported
    assert "ibmi.adapter" in imported
