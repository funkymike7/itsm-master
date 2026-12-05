"""Lab /reports workspace: ink-navy cards, one trend, not Grafana."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"
PAGE = WEB / "app/reports/page.tsx"
ALIAS = WEB / "app/reporting/page.tsx"
NAV = WEB / "lib/nav-config.ts"
API = WEB / "lib/api.ts"
ADR = ROOT / "docs/adr/0056-lab-reports.md"


def _joined() -> str:
    paths = [PAGE, ALIAS, NAV, API, WEB / "components/nav-icons.tsx"]
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


@pytest.mark.unit
def test_reports_workspace_is_not_a_stub() -> None:
    page = PAGE.read_text(encoding="utf-8")
    assert "StubWorkspacePage" not in page
    assert "fetchLabReport" in page
    assert "report-cards" in page
    assert "report-trend" in page
    assert "heightPx" in page
    assert "plotPx" in page
    assert "height: `${heightPx}px`" in page
    assert "height: `${height}%`" not in page
    assert "bg-primary" in page
    assert "text-primary-foreground" in page
    assert "Grafana" in page
    assert "graph vendor" in page.lower()
    assert "executions API" in page
    assert 'redirect("/reports")' in ALIAS.read_text(encoding="utf-8")
    assert 'href: "/reports"' in NAV.read_text(encoding="utf-8")
    assert "export async function fetchLabReport" in API.read_text(encoding="utf-8")
    assert "/api/v1/reports" in API.read_text(encoding="utf-8")


@pytest.mark.unit
def test_reports_pages_have_no_execute_or_chart_vendor() -> None:
    joined = _joined()
    lowered = joined.lower()
    assert "Execute" not in joined
    assert "/api/v1/executions" not in joined
    assert 'name="tenant_id"' not in joined
    assert "recharts" not in lowered
    assert "chart.js" not in lowered
    assert "chartjs" not in lowered
    assert "cytoscape" not in lowered
    assert "grafana" in PAGE.read_text(encoding="utf-8").lower()
    page = PAGE.read_text(encoding="utf-8")
    assert "executions API" in page
    assert "Helix" not in page
    assert "theCandidate" not in lowered


@pytest.mark.unit
def test_adr_0056_matches_ui_invariants() -> None:
    adr = ADR.read_text(encoding="utf-8")
    assert "ITSM-RPT-001" in adr
    assert "ink-navy" in adr.lower() or "ink navy" in adr.lower()
    assert "0.9.0-phase9" in adr
    assert "grafana" in adr.lower()
    assert "Not Phase 10" in adr
