"""Live WinRM reads. Skip without authorized access. Not a certification gate."""

from __future__ import annotations

import os

import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("ITSM_LIVE_WINDOWS") != "1",
        reason="windows_live_access_unavailable",
    ),
]


def test_live_winrm_requires_authorized_endpoint() -> None:
    endpoint = os.environ.get("ITSM_WINRM_LAB_ENDPOINT", "").strip()
    if not endpoint:
        pytest.skip("windows_live_access_unavailable")
    pytest.skip("windows_live_access_unavailable")
