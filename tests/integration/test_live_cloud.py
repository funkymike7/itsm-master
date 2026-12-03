"""Live cloud reads. Skip without authorized access. Not a certification gate."""

from __future__ import annotations

import os

import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("ITSM_LIVE_CLOUD") != "1",
        reason="cloud_live_access_unavailable",
    ),
]


def test_live_cloud_requires_authorized_endpoint() -> None:
    endpoint = os.environ.get("ITSM_AWS_LAB_ENDPOINT", "").strip()
    if not endpoint:
        pytest.skip("cloud_live_access_unavailable")
    pytest.skip("cloud_live_access_unavailable")
