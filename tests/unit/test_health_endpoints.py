from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from itsm_api.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.mark.unit
def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.unit
def test_ready_503_when_postgres_down(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class BoomEngine:
        def connect(self):
            raise SQLAlchemyError("postgres down")

    monkeypatch.setattr("itsm_api.health.get_engine", lambda: BoomEngine())
    response = client.get("/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == 503
    assert body["code"] == "not_ready"
    assert body["checks"] == {"postgres": "error"}
    assert response.headers["content-type"].startswith("application/problem+json")


@pytest.mark.unit
def test_execution_route_is_disabled_stub(client: TestClient) -> None:
    paths = list(app.openapi()["paths"])
    assert "/api/v1/executions" in paths
    response = client.post(
        "/api/v1/executions",
        json={"capability": "shell", "target_id": "lab-target"},
    )
    assert response.status_code == 403
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "execution_disabled"
    assert body["status"] == 403
