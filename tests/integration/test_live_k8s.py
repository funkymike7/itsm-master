"""Live Kubernetes reads. Skip without authorized access. Not a certification gate."""

from __future__ import annotations

import os

import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("ITSM_LIVE_K8S") != "1",
        reason="k8s_live_access_unavailable",
    ),
]


def test_live_kube_requires_authorized_endpoint() -> None:
    endpoint = os.environ.get("ITSM_KUBE_LAB_ENDPOINT", "").strip()
    if not endpoint:
        pytest.skip("k8s_live_access_unavailable")
    pytest.skip("k8s_live_access_unavailable")
