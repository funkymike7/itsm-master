from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


@pytest.mark.unit
def test_event_status_maps_unknown() -> None:
    text = (WEB / "lib/event-status.ts").read_text(encoding="utf-8")
    assert 'label = "unknown"' in text
    assert "suppressed" in text


@pytest.mark.unit
def test_noc_is_not_grafana_and_has_no_execute() -> None:
    sources = [
        WEB / "app/noc/page.tsx",
        WEB / "app/noc/actions.ts",
        WEB / "app/noc/window-form.tsx",
        WEB / "app/noc/impact-tree.tsx",
        WEB / "components/app-shell.tsx",
    ]
    joined = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    assert "Execute" not in joined
    assert "/api/v1/executions" not in joined
    assert "grafana" in joined.lower()
    assert "Not Grafana" in (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    assert "impactForest" in (WEB / "lib/impact-tree.ts").read_text(encoding="utf-8")


@pytest.mark.unit
def test_impact_forest_nests_from_root_not_edge_direction() -> None:
    text = (WEB / "lib/impact-tree.ts").read_text(encoding="utf-8")
    assert "visited" in text
    assert "addEdge(edge.to_id, edge.from_id)" in text
    assert "attach(rootId)" in text


@pytest.mark.unit
def test_window_form_does_not_send_tenant_id() -> None:
    form = (WEB / "app/noc/window-form.tsx").read_text(encoding="utf-8")
    actions = (WEB / "app/noc/actions.ts").read_text(encoding="utf-8")
    assert 'name="tenant_id"' not in form
    assert "tenant_id" not in actions.split("createEventWindow(")[1].split(")")[0]


@pytest.mark.unit
def test_adr_0027_keeps_grafana_off() -> None:
    adr = (ROOT / "docs/adr/0027-noc-ui.md").read_text(encoding="utf-8")
    assert "ITSM-NOC-001" in adr
    assert "grafana" in adr.lower()
    assert "0.9.0-phase9" in adr
    assert "list/tree" in adr.lower()
