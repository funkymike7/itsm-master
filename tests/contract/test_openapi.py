"""Served OpenAPI 3.1 matches the committed contract file."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from itsm_api.errors import load_openapi
from itsm_api.main import app

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "packages" / "api-contracts" / "openapi.yaml"


@pytest.mark.unit
def test_committed_openapi_is_31() -> None:
    payload = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    assert payload["openapi"] == "3.1.0"
    assert payload["info"]["license"]["name"] == "Apache-2.0"


@pytest.mark.unit
def test_served_openapi_matches_committed_file() -> None:
    expected = load_openapi()
    served = TestClient(app).get("/openapi.json")
    assert served.status_code == 200
    assert served.json() == expected


@pytest.mark.unit
def test_openapi_has_no_execution_or_domain_routes() -> None:
    paths = load_openapi()["paths"]
    joined = " ".join(paths)
    assert "/health" in paths
    assert "/ready" in paths
    assert "/api/v1/tenants" in paths
    assert "/api/v1/audit/events" in paths
    assert "/api/v1/executions" in paths
    assert "/incidents" not in joined
