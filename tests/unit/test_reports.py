"""Lab reports: denominators, no Grafana, not in frozen OpenAPI."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
import yaml

from itsm_api.modules.reports.types import CARD_KEYS, DENOMINATORS, TREND_KEY

ROOT = Path(__file__).resolve().parents[2]
SERVICE = ROOT / "apps/api/src/itsm_api/modules/reports/service.py"
ROUTER = ROOT / "apps/api/src/itsm_api/routers/reports.py"
DASHBOARDS = ROOT / "apps/api/src/itsm_api/routers/dashboards.py"
OPENAPI = ROOT / "packages/api-contracts/openapi.yaml"
COMPOSE = ROOT / "docker-compose.yml"
ADR = ROOT / "docs/adr/0056-lab-reports.md"


@pytest.mark.unit
def test_denominators_cover_card_and_trend_keys() -> None:
    assert TREND_KEY == "open_events"
    for key in CARD_KEYS:
        assert key in DENOMINATORS
        assert DENOMINATORS[key]
    assert TREND_KEY in CARD_KEYS


@pytest.mark.unit
def test_lab_reports_path_is_not_in_frozen_openapi() -> None:
    payload = yaml.safe_load(OPENAPI.read_text(encoding="utf-8"))
    paths = payload["paths"]
    assert payload["info"]["version"] == "0.9.0-phase9"
    assert "/reports" not in paths
    assert "/api/v1/reports" not in paths
    assert "/dashboards/executive" in paths


@pytest.mark.unit
def test_default_compose_does_not_enable_grafana() -> None:
    text = COMPOSE.read_text(encoding="utf-8")
    assert "grafana" not in text.lower()


@pytest.mark.unit
def test_reports_service_does_not_import_execute_or_connectors() -> None:
    tree = ast.parse(SERVICE.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
            names.add(node.module)
    forbidden = names & {"socket", "httpx", "requests", "boto3", "kubernetes", "subprocess"}
    assert not forbidden
    source = SERVICE.read_text(encoding="utf-8")
    assert "itsm_api.modules.execution" not in source
    assert "POST /executions" not in source
    assert "grafana.com" not in source.lower()
    assert "helix" not in source.lower()


@pytest.mark.unit
def test_lab_router_is_read_only_and_ignores_query_tenant() -> None:
    text = ROUTER.read_text(encoding="utf-8")
    assert '@router.get("/reports")' in text
    assert '@router.get("/api/v1/reports")' in text
    assert "@router.post" not in text
    assert "JWT GUC only" in text
    dash = DASHBOARDS.read_text(encoding="utf-8")
    assert "include_tokens" in dash
    assert 'payload["reports"]' in dash


@pytest.mark.unit
def test_adr_0056_records_lab_reports() -> None:
    text = ADR.read_text(encoding="utf-8")
    assert "ITSM-RPT-001" in text
    assert "0.9.0-phase9" in text
    assert "FORCE RLS" in text
    assert "Grafana" in text
    assert "graph vendor" in text
    assert "JWT GUC" in text
    assert "Not Phase 10" in text
    assert "IBM i" in text
    assert "/reports" in text
    assert "include=reports" in text
    assert "Execute" in text
