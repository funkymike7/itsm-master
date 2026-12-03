"""POST /executions is 403; mock adapter execute is compiled out."""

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


def test_post_executions_is_403_problem() -> None:
    client = TestClient(app)
    response = client.post(
        "/api/v1/executions",
        json={"capability": "reboot", "target_id": "ci-lab-1", "parameters": {}},
    )
    assert response.status_code == 403
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "execution_disabled"
    assert body["type"] == "https://itsm.local/problems/execution-disabled"
    assert "disabled" in body["detail"].lower()


def test_executions_alias_without_prefix_is_403() -> None:
    client = TestClient(app)
    response = client.post("/executions", json={"capability": "shell", "target_id": "x"})
    assert response.status_code == 403
    assert response.json()["code"] == "execution_disabled"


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
