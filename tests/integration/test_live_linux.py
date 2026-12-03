"""Live SSH reads. Skip without authorized access. Not a certification gate."""

from __future__ import annotations

import os

import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("ITSM_LIVE_LINUX") != "1",
        reason="linux_live_access_unavailable",
    ),
]


def test_live_ssh_requires_authorized_endpoint() -> None:
    endpoint = os.environ.get("ITSM_SSH_LAB_ENDPOINT", "").strip()
    if not endpoint:
        pytest.skip("linux_live_access_unavailable")
    pytest.skip("linux_live_access_unavailable")
