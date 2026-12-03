"""In-process adapter factory. No live IO. Unknown platforms are unsupported."""

from __future__ import annotations

from _sdk.contract import CAPABILITIES, CapabilityUnsupportedError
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

MOCK_CAPABILITY_DOCUMENT = {
    name: name
    not in {
        "execute_approved_action",
        "request_rollback",
        "cancel_execution",
    }
    for name in CAPABILITIES
}


def get_adapter(*, platform: str, mode: str) -> MockAdapter:
    """Return the in-process mock adapter. No sockets, SDKs, or subprocesses."""
    if mode != MOCK_MODE:
        raise CapabilityUnsupportedError("live_read adapters are not enabled")
    if platform != MOCK_PLATFORM:
        raise CapabilityUnsupportedError(
            f"platform {platform} has no adapter in this phase"
        )
    return MockAdapter()
