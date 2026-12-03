"""In-process adapter factory. Live-read uses FakeTransport. No sockets."""

from __future__ import annotations

from typing import Any

from _sdk.contract import CAPABILITIES, CapabilityUnsupportedError, Connector
from _sdk.mock import MockAdapter

MOCK_PLATFORM = "mock"
MOCK_MODE = "mock"
LIVE_READ_MODE = "live_read"

PLATFORMS = frozenset(
    {
        "mock",
        "windows",
        "linux",
        "kubernetes",
        "aws",
        "azure",
        "gcp",
        "oci",
        "ibmi",
    }
)
MODES = frozenset({MOCK_MODE, LIVE_READ_MODE})
LIVE_READ_IMPLEMENTED = frozenset({"mock", "windows", "linux", "kubernetes", "aws", "ibmi"})
LIVE_READ_UNSUPPORTED = frozenset({"azure", "gcp", "oci"})

MOCK_CAPABILITY_DOCUMENT = {
    name: name
    not in {
        "execute_approved_action",
        "request_rollback",
        "cancel_execution",
    }
    for name in CAPABILITIES
}


def get_adapter(
    *,
    platform: str,
    mode: str,
    credential: str | None = None,
    transport: Any = None,
) -> Connector:
    """Return a mock or gated live-read adapter. No sockets, SDKs, or subprocesses."""
    if mode == MOCK_MODE:
        return _mock_adapter(platform)
    if mode != LIVE_READ_MODE:
        raise CapabilityUnsupportedError(f"mode {mode} is not supported")
    if platform in LIVE_READ_UNSUPPORTED:
        raise CapabilityUnsupportedError(f"{platform} live-read is not the implemented family")
    if platform not in LIVE_READ_IMPLEMENTED:
        raise CapabilityUnsupportedError(f"platform {platform} has no adapter in this phase")
    return _live_adapter(platform, credential=credential, transport=transport)


def _mock_adapter(platform: str) -> Connector:
    if platform == MOCK_PLATFORM:
        return MockAdapter()
    if platform == "windows":
        from windows.adapter import WindowsAdapter

        return WindowsAdapter()
    if platform == "linux":
        from linux.adapter import LinuxAdapter

        return LinuxAdapter()
    if platform == "kubernetes":
        from kubernetes.adapter import KubernetesAdapter

        return KubernetesAdapter()
    if platform == "aws":
        from aws.adapter import AwsAdapter

        return AwsAdapter()
    if platform == "azure":
        from azure.adapter import AzureAdapter

        return AzureAdapter()
    if platform == "gcp":
        from gcp.adapter import GcpAdapter

        return GcpAdapter()
    if platform == "oci":
        from oci.adapter import OciAdapter

        return OciAdapter()
    if platform == "ibmi":
        from ibmi.adapter import IbmiAdapter

        return IbmiAdapter()
    raise CapabilityUnsupportedError(f"platform {platform} has no adapter in this phase")


def _live_adapter(platform: str, *, credential: str | None, transport: Any) -> Connector:
    kwargs: dict[str, Any] = {"credential": credential, "transport": transport}
    if platform == "windows":
        from windows.live import WindowsLiveAdapter

        return WindowsLiveAdapter(**kwargs)
    if platform == "linux":
        from linux.live import LinuxLiveAdapter

        return LinuxLiveAdapter(**kwargs)
    if platform == "kubernetes":
        from kubernetes.live import KubernetesLiveAdapter

        return KubernetesLiveAdapter(**kwargs)
    if platform == "aws":
        from aws.live import AwsLiveAdapter

        return AwsLiveAdapter(**kwargs)
    if platform == "ibmi":
        from ibmi.live import IbmiLiveAdapter

        return IbmiLiveAdapter(**kwargs)
    from _sdk.live import LiveReadAdapter

    return LiveReadAdapter(platform=platform, **kwargs)
