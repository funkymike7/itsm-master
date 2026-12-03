from __future__ import annotations

import os

import httpx
import pytest

pytestmark = pytest.mark.integration


@pytest.mark.skipif(
    os.environ.get("ITSM_LIVE_API") != "1",
    reason="set ITSM_LIVE_API=1 to hit Compose",
)
def test_live_loopback_health_and_ready() -> None:
    health = httpx.get("http://127.0.0.1:8000/health", timeout=5.0)
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    ready = httpx.get("http://127.0.0.1:8000/ready", timeout=5.0)
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "checks": {"postgres": "ok"}}
