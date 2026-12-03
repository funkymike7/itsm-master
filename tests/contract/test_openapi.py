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
def test_openapi_has_incidents_and_not_later_domains() -> None:
    paths = load_openapi()["paths"]
    assert "/health" in paths
    assert "/ready" in paths
    assert "/metrics" in paths
    assert "/api/v1/metrics" in paths
    assert "/api/v1/tenants" in paths
    assert "/api/v1/audit/events" in paths
    assert "/api/v1/executions" in paths
    assert "/api/v1/incidents" in paths
    assert "/incidents/{id}/transitions" in paths
    assert "/api/v1/problems" in paths
    assert "/problems/{id}/transitions" in paths
    assert "/api/v1/changes" in paths
    assert "/changes/{id}/transitions" in paths
    assert "/api/v1/requests" in paths
    assert "/api/v1/work-orders" in paths
    assert "/api/v1/catalog/offerings" in paths
    assert "/api/v1/cmdb/items" in paths
    assert "/api/v1/cmdb/relationships" in paths
    assert "/api/v1/services/{id}/health" in paths
    assert "/api/v1/sla/policies" in paths
    assert "/api/v1/sla/timers" in paths
    assert "/api/v1/events" in paths
    assert "/events" in paths
    assert "/api/v1/events/batch" in paths
    assert "/events/batch" in paths
    assert "/api/v1/events/windows" in paths
    assert "/events/windows" in paths
    assert "/api/v1/events/groups" in paths
    assert "/events/groups" in paths
    assert "/api/v1/incidents" in paths
    assert "/api/v1/ai/invocations" in paths
    assert "/ai/invocations" in paths
    assert "/api/v1/ai/invocations/{id}" in paths
    assert "/ai/complete" not in paths
    assert "/api/v1/ai/complete" not in paths
    assert "/knowledge/search" in paths
    assert "/api/v1/knowledge/search" in paths
    assert "/api/v1/knowledge/articles" in paths
    assert "/knowledge/articles" in paths
    assert "/incidents/{id}/investigations" in paths
    assert "/api/v1/incidents/{id}/investigations" in paths
    assert "/incidents/{id}/investigations/{investigationId}" in paths
    assert "/solutions" in paths
    assert "/api/v1/solutions" in paths
    assert "/solutions/{id}/reviews" in paths
    assert "/knowledge/drafts" in paths
    assert "/api/v1/knowledge/drafts" in paths
    assert "/knowledge/articles/{id}/transitions" in paths
    assert "/packages" in paths
    assert "/api/v1/packages" in paths
    assert "/packages/{id}" in paths
    assert "/api/v1/packages/{id}" in paths
    assert "/packages/{id}/revisions" in paths
    assert "/api/v1/packages/{id}/revisions" in paths
    assert "/policies" in paths
    assert "/api/v1/policies" in paths
    assert "/policies/{id}" in paths
    assert "/api/v1/policies/{id}" in paths
    assert "/policies/{id}/revisions" in paths
    assert "/api/v1/policies/{id}/revisions" in paths
    assert "/policies/evaluate" in paths
    assert "/api/v1/policies/evaluate" in paths
    assert "/approvals" in paths
    assert "/api/v1/approvals" in paths
    assert "/approvals/{id}" in paths
    assert "/api/v1/approvals/{id}" in paths
    assert "/approvals/{id}/check" in paths
    assert "/api/v1/approvals/{id}/check" in paths
    assert "/executions/{id}" in paths
    assert "/api/v1/executions/{id}" in paths
    assert "/executions/{id}/validations" in paths
    assert "/api/v1/executions/{id}/validations" in paths
    assert "/connectors" in paths
    assert "/api/v1/connectors" in paths
    assert "/connectors/{id}" in paths
    assert "/api/v1/connectors/{id}" in paths
    assert "/connectors/{id}/test-connection" in paths
    assert "/api/v1/connectors/{id}/test-connection" in paths
    assert "/connectors/{id}/diagnostics" in paths
    assert "/api/v1/connectors/{id}/diagnostics" in paths
    assert "/targets" in paths
    assert "/api/v1/targets" in paths
    assert "/targets/{id}" in paths
    assert "/api/v1/targets/{id}" in paths
    assert "/targets/{id}/diagnostics" in paths
    assert "/api/v1/targets/{id}/diagnostics" in paths
    assert "/authorize_execution" not in paths
    assert load_openapi()["info"]["version"] == "0.9.0-phase9"
    live_errors = paths["/api/v1/connectors/{id}/diagnostics"]["post"]["responses"]
    assert "503" in live_errors
    assert "422" in live_errors
    test_conn = paths["/api/v1/connectors/{id}/test-connection"]["post"]["responses"]
    assert "503" in test_conn
    summary = load_openapi()["info"]["summary"]
    assert "lab/pilot" in summary
    assert "not production activation" in summary
    assert "execute-on-live" in summary
    assert "Major-incident declaration is not execution authorization" in summary
    assert "An asset is not a configuration item" in summary
    assert "A release record is not execution authorization" in summary
    assert "A form revision is not an executable expression" in summary
    assert "Executive metrics are compute-on-read and are not Grafana" in summary
    assert "An improvement record is not ROI and is not execution authorization" in summary
    assert "FORCE RLS" in summary
    assert "embeddings" in summary
    assert "Valkey and SeaweedFS stay undeployed" in summary
    assert "Grafana/obs stays off" in summary
    assert "Rate limits return RFC 9457 429" in summary
    assert "Webhook ingest is HMAC-authenticated" in summary
    assert "GET /metrics is loopback Prometheus text without tenant labels" in summary
    assert paths["/metrics"]["get"].get("security") == []
    assert "404" in paths["/metrics"]["get"]["responses"]
    assert "/events/webhook" in paths
    assert "/api/v1/events/webhook" in paths
    webhook = paths["/api/v1/events/webhook"]["post"]
    assert webhook.get("security") == []
    assert "429" in webhook["responses"]
    assert "401" in webhook["responses"]
    assert "412" in paths["/api/v1/incidents/{id}"]["patch"]["responses"]
    assert "/api/v1/executions/live" not in paths
    assert "/incidents/{id}/major" in paths
    assert "/api/v1/incidents/{id}/major" in paths
    assert "/incidents/{id}/major/stand-down" in paths
    assert "/api/v1/incidents/{id}/major/stand-down" in paths
    assert "/incidents/{id}/timeline" in paths
    assert "/api/v1/incidents/{id}/timeline" in paths
    assert "/incidents/{id}/communications" in paths
    assert "/api/v1/incidents/{id}/communications" in paths
    assert "/incidents/{id}/pir" in paths
    assert "/api/v1/incidents/{id}/pir" in paths
    assert "400" in paths["/api/v1/incidents/{id}/major"]["post"]["responses"]
    assert "/assets" in paths
    assert "/api/v1/assets" in paths
    assert "/assets/{id}" in paths
    assert "/api/v1/assets/{id}" in paths
    assert "/assets/{id}/transitions" in paths
    assert "/api/v1/assets/{id}/transitions" in paths
    assert "400" in paths["/api/v1/assets"]["post"]["responses"]
    assert "/releases" in paths
    assert "/api/v1/releases" in paths
    assert "/releases/{id}" in paths
    assert "/api/v1/releases/{id}" in paths
    assert "/releases/{id}/transitions" in paths
    assert "/releases/{id}/deployments" in paths
    assert "/api/v1/releases/{id}/deployments" in paths
    assert "400" in paths["/api/v1/releases"]["post"]["responses"]
    assert "/catalog/offerings/{id}/forms" in paths
    assert "/api/v1/catalog/offerings/{id}/forms" in paths
    assert "/catalog/offerings/{id}/forms/{revision}" in paths
    assert "/catalog/offerings/{id}/forms/{revision}/publish" in paths
    assert "/catalog/offerings/{id}/forms/{revision}/test" in paths
    assert "400" in paths["/api/v1/catalog/offerings/{id}/forms"]["post"]["responses"]
    assert "400" in paths["/api/v1/requests"]["post"]["responses"]
    assert "/dashboards/executive" in paths
    assert "/api/v1/dashboards/executive" in paths
    assert "/dashboards/executive/snapshots" in paths
    assert "/api/v1/dashboards/executive/snapshots" in paths
    assert "503" in paths["/api/v1/dashboards/executive/snapshots"]["post"]["responses"]
    assert "/improvements" in paths
    assert "/api/v1/improvements" in paths
    assert "/improvements/{id}" in paths
    assert "/api/v1/improvements/{id}" in paths
    assert "/improvements/{id}/transitions" in paths
    assert "/api/v1/improvements/{id}/transitions" in paths
    assert "400" in paths["/api/v1/improvements"]["post"]["responses"]
