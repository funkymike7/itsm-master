"""Compute-on-read executive metrics. Zeros, not Grafana, not execute."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from itsm_api.modules.dashboards.types import DENOMINATORS, PRIORITIES

ROOT = Path(__file__).resolve().parents[2]
SERVICE = ROOT / "apps/api/src/itsm_api/modules/dashboards/service.py"
COMPOSE = ROOT / "docker-compose.yml"


@pytest.mark.unit
def test_denominators_cover_metric_keys() -> None:
    assert PRIORITIES == ("P1", "P2", "P3", "P4")
    for key in (
        "open_incidents_by_priority",
        "sla_paused_count",
        "sla_breach_count",
        "major_incident_active_count",
        "change_failure_recorded_count",
        "request_backlog_count",
        "request_backlog_oldest_age_seconds",
        "asset_in_use_count",
        "release_in_progress_count",
        "improvement_open_count",
    ):
        assert key in DENOMINATORS
        assert DENOMINATORS[key]


@pytest.mark.unit
def test_default_compose_does_not_enable_grafana() -> None:
    text = COMPOSE.read_text(encoding="utf-8")
    assert "grafana" not in text.lower()


@pytest.mark.unit
def test_dashboard_service_does_not_import_execute_or_connectors() -> None:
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
    assert "grafana" not in source.lower()
