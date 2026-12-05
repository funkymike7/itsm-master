"""NOC relationship view chrome. Not Grafana. No graph vendor."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


@pytest.mark.unit
def test_event_graph_view_pans_without_grafana_or_vendor() -> None:
    page = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    mapping = (WEB / "app/noc/event-graph.tsx").read_text(encoding="utf-8")
    listing = (WEB / "app/noc/event-graph-list.tsx").read_text(encoding="utf-8")
    layout = (WEB / "lib/event-graph-layout.ts").read_text(encoding="utf-8")
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    assert 'id: "graph"' in page
    assert "Relationships" in page
    assert "EventGraphMap" in page
    assert "EventGraphList" in page
    assert "includeGraph" in page
    assert "List view" in page
    assert "layoutEventGraph" in layout
    assert "elbowPath" in layout
    assert "IBM Plex Sans" in mapping
    assert "IBM Plex Mono" in mapping
    assert 'stroke="var(--primary)"' in mapping
    assert "data-event-graph" in mapping
    assert "Zoom in" in mapping
    assert "derived inverse" in listing.lower()
    assert "include=graph" in api
    assert "cytoscape" not in mapping.lower()
    assert "d3" not in mapping.lower()
    assert "grafana" not in mapping.lower() or "Not Grafana" in mapping
    assert "Execute" not in mapping
    assert "Helix" not in mapping
    assert "Helix" not in page
    assert "Execute" not in page
