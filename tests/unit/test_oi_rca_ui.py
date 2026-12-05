"""NOC Root Cause / Impact / ITSM Records chrome. Not Grafana."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


@pytest.mark.unit
def test_noc_rca_impact_itsm_views_use_nested_lists() -> None:
    page = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    rca = (WEB / "app/noc/rca-list.tsx").read_text(encoding="utf-8")
    impact = (WEB / "app/noc/impact-list.tsx").read_text(encoding="utf-8")
    links = (WEB / "app/noc/itsm-links-list.tsx").read_text(encoding="utf-8")
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    types = (WEB / "lib/types.ts").read_text(encoding="utf-8")
    assert 'id: "rca"' in page
    assert 'id: "impact"' in page
    assert 'id: "itsm"' in page
    assert "Root Cause" in page
    assert "ITSM Records" in page
    assert "RcaList" in page
    assert "ImpactList" in page
    assert "ItsmLinksList" in page
    assert "List view" in page
    assert "data-rca-list" in rca
    assert "Problem Management" in rca
    assert "data-impact-list" in impact
    assert "not a service outage" in impact.lower() or "redundant" in impact.lower()
    assert "unknown" in impact.lower()
    assert "data-itsm-links" in links
    assert "independent" in links.lower()
    assert "include=rca" in api
    assert "root_cause" in types
    assert "itsm_links" in types
    assert "cytoscape" not in rca.lower()
    assert "grafana" not in page.lower() or "not grafana" in page.lower()
    assert "Helix" not in page
    assert "Execute" not in page
    assert "Helix" not in rca
    assert "Execute" not in rca
