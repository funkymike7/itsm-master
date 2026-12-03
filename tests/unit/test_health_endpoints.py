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
def test_no_execution_routes_registered() -> None:
    paths = list(app.openapi()["paths"])
    assert "/health" in paths
    assert "/ready" in paths
    for path in paths:
        assert "/executions" not in path
        assert "execution" not in path.lower()
