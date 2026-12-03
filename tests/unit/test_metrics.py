"""Loopback /metrics exposition. No tenant labels. No Grafana/k6."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from itsm_api.main import app
from itsm_api.metrics import inc_rate_limited, reset_metrics

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = ("tenant_id", "tenant=", "subject=", "incident_id", "user_id", "email=", "ci_name")


@pytest.mark.unit
def test_metrics_is_prometheus_text_without_high_cardinality_labels() -> None:
    reset_metrics()
    inc_rate_limited()
    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert "itsm_http_requests_total" in body
    assert "itsm_http_request_duration_seconds" in body
    assert "itsm_rate_limited_total" in body
    assert 'route_template="/health"' in body
    assert 'status_class="2xx"' in body
    lowered = body.lower()
    for needle in FORBIDDEN:
        assert needle not in lowered, needle
    dual = client.get("/api/v1/metrics")
    assert dual.status_code == 200
    assert "itsm_rate_limited_total 1" in dual.text


@pytest.mark.unit
def test_metrics_non_loopback_is_404() -> None:
    reset_metrics()
    client = TestClient(app, client=("203.0.113.10", 50000))
    response = client.get("/metrics")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


@pytest.mark.unit
def test_render_metrics_has_few_histogram_buckets() -> None:
    reset_metrics()
    TestClient(app).get("/health")
    text = TestClient(app).get("/metrics").text
    bucket_lines = [line for line in text.splitlines() if "_bucket{" in line]
    assert 1 <= len(bucket_lines) <= 16
    assert any('le="+Inf"' in line for line in bucket_lines)


@pytest.mark.unit
def test_compose_and_ci_have_no_grafana_k6_or_locust() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert "grafana" not in compose["services"]
    assert "prometheus" not in compose["services"]
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "k6" not in ci.lower()
    assert "locust" not in ci.lower()
    load = (ROOT / "tests/performance/test_lab_load.py").read_text(encoding="utf-8")
    assert "/executions" not in load
    assert "connectors" not in load
    assert "ibmi" not in load.lower()
    assert "ibm_i" not in load
    assert "k6" not in load
    assert "locust" not in load
