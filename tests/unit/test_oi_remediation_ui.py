"""NOC / Desk mocked remediation chrome. Not Grafana."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


@pytest.mark.unit
def test_noc_and_desk_remediation_views_use_nested_lists() -> None:
    page = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    remediations = (WEB / "app/noc/remediations-list.tsx").read_text(encoding="utf-8")
    desk = (WEB / "app/desk/[id]/page.tsx").read_text(encoding="utf-8")
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    types = (WEB / "lib/types.ts").read_text(encoding="utf-8")
    assert 'id: "remediation"' in page
    assert "RemediationsList" in page
    assert "data-remediations-list" in remediations
    assert "triage metadata" in remediations.lower()
    assert "child" in remediations.lower()
    assert "data-testid=\"no-execute\"" in desk
    assert "AUTO_REMEDIATION" in desk
    assert "/api/v1/intelligence/remediations" in api
    assert "RemediationSuggestion" in types
    assert "cytoscape" not in remediations.lower()
    assert "grafana" not in page.lower() or "not grafana" in page.lower()
    assert "Helix" not in page
    assert "Helix" not in remediations
    assert "Execute" not in page
    assert "BMC" not in page
