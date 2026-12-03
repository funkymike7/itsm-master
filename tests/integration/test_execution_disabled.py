"""Ungated execute stays disabled; anonymous POST is unauthorized."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from itsm_api.main import app

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "connectors"))

from _sdk.contract import ExecutionDisabledError  # noqa: E402
from _sdk.mock import EXECUTE_ENABLED, MockAdapter  # noqa: E402

pytestmark = pytest.mark.integration


def test_post_executions_without_token_is_401() -> None:
    client = TestClient(app)
    response = client.post(
        "/api/v1/executions",
        json={"capability": "reboot", "target_id": "ci-lab-1", "parameters": {}},
    )
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "unauthorized"


def test_executions_alias_without_prefix_is_401() -> None:
    client = TestClient(app)
    response = client.post("/executions", json={"capability": "shell", "target_id": "x"})
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_mock_adapter_execute_is_disabled() -> None:
    assert EXECUTE_ENABLED is False
    adapter = MockAdapter()
    assert adapter.execute_enabled is False
    capabilities = adapter.discover_capabilities()
    assert "discover_capabilities" in capabilities
    assert "execute_approved_action" in capabilities
    assert adapter.test_connection() is True
    with pytest.raises(ExecutionDisabledError):
        adapter.execute_approved_action(capability="reboot", target_id="ci-lab-1")
