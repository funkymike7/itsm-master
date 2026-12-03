from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from itsm_api.main import app

pytestmark = pytest.mark.integration


def test_ready_ok_after_migrate(migrated_database) -> None:
    client = TestClient(app)
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"postgres": "ok"}}


def test_health_ok_with_database(migrated_database) -> None:
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
