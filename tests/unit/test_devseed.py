from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.lab import (
    SEED_CONNECTOR_KEYS,
    SEED_EVENT_KEYS,
    SEED_INCIDENT_KEYS,
    SEED_OFFERING_KEYS,
    SEED_REQUEST_KEYS,
    SEED_TARGET_KEYS,
    SEED_WINDOW_KEY,
)

ROOT = Path(__file__).resolve().parents[2]
DEVSEED = ROOT / "apps/api/src/itsm_api/devseed.py"


@pytest.mark.unit
def test_demo_seed_keys_cover_alpha_and_beta() -> None:
    assert len(SEED_INCIDENT_KEYS) == 6
    assert len(SEED_EVENT_KEYS) == 7
    assert len(SEED_OFFERING_KEYS) == 3
    assert len(SEED_REQUEST_KEYS) == 3
    assert len(SEED_CONNECTOR_KEYS) == 4
    assert len(SEED_TARGET_KEYS) == 2
    assert SEED_WINDOW_KEY.startswith("seed-win-")
    assert any("alpha" in key for key in SEED_INCIDENT_KEYS)
    assert any("beta" in key for key in SEED_INCIDENT_KEYS)
    assert any("alpha" in key for key in SEED_EVENT_KEYS)
    assert any("beta" in key for key in SEED_EVENT_KEYS)
    assert any("alpha" in key for key in SEED_OFFERING_KEYS)
    assert any("beta" in key for key in SEED_OFFERING_KEYS)
    assert any("alpha" in key for key in SEED_CONNECTOR_KEYS)
    assert any("beta" in key for key in SEED_CONNECTOR_KEYS)


@pytest.mark.unit
def test_seed_writes_mock_demo_records_only() -> None:
    text = DEVSEED.read_text(encoding="utf-8")
    assert "_seed_demo_records(sa_url)" in text
    assert 'body={"platform": platform, "mode": "mock"}' in text
    assert "live_read" not in text
    assert "Helix" not in text
    assert "theCandidate" not in text.lower()
    assert "the-candidate" not in text.lower()
    assert "POST /executions" not in text
    assert '"environment": "lab"' in text
    assert "iter_windows_articles" in text
    assert "iter_linux_articles" in text
    assert "iter_kubernetes_articles" in text
    assert "iter_network_articles" in text
    assert "iter_database_articles" in text
    assert "iter_iseries_articles" in text
    assert "iter_middleware_articles" in text
    assert "iter_application_articles" in text
    assert "iter_azure_articles" in text
    assert "iter_aws_articles" in text
    assert "lab_published=True" in text
    assert "_seed_oi_event_graph(sa_url)" in text
    assert "_seed_oi_rca_impact(sa_url)" in text
    assert "_seed_oi_scheduled_agents(sa_url)" in text
    assert "_seed_oi_remediation_binding(sa_url)" in text
    assert "_seed_lab_reports(sa_url)" in text
