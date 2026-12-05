from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


@pytest.mark.unit
def test_event_stream_washes_rows_by_severity_with_words() -> None:
    page = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    stream = (WEB / "app/noc/event-stream.tsx").read_text(encoding="utf-8")
    status = (WEB / "lib/event-status.ts").read_text(encoding="utf-8")
    css = (WEB / "app/globals.css").read_text(encoding="utf-8")
    badge = (WEB / "components/status-badge.tsx").read_text(encoding="utf-8")
    assert "eventSeverityRowClass" in page
    assert "data-severity=" in stream
    assert "rowClass" in stream
    assert "StatusBadge label={eventStatusLabel" in page
    assert "StatusBadge label={event.severity" in page
    assert 'critical: "bg-status-critical-soft text-foreground' in status
    assert "bg-status-warning-soft" in status
    assert "bg-status-minor-soft" in status
    assert "Never color-only" in status
    assert "filter: brightness" in css
    assert "background: var(--background);" not in css.split("tbody tr:hover")[1].split("}")[0]
    assert 'raw === "major"' in badge
    assert "grafana" not in page.lower() or "not grafana" in page.lower()
    assert "Execute" not in page
    assert "Helix" not in page


@pytest.mark.unit
def test_event_id_opens_that_event() -> None:
    href = (WEB / "lib/event-href.ts").read_text(encoding="utf-8")
    page = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    stream = (WEB / "app/noc/event-stream.tsx").read_text(encoding="utf-8")
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    assert "eventIdHref" in page
    assert "eventIdHref(event)" in page
    assert "href={row.href}" in stream
    assert "text-primary underline underline-offset-2" in page
    assert "hover:underline" not in page.split("const linkClass")[1].split(";")[0]
    assert "{event.display_id}" in page
    assert 'return `/noc?view=stream&event=${event.id}`' in href
    assert "/desk/" not in href
    assert "incident_id" not in href
    assert "getEvent" in api
    assert "GET /events/{" in page
    assert "Not an incident record" in page
    assert 'data-testid="noc-host"' in stream
    assert '["host", "Host"]' in page
    assert "eventHost" in page
    assert "href={`/cmdb/${host.cmdbId}`}" in page
    host = (WEB / "lib/event-host.ts").read_text(encoding="utf-8")
    assert 'candidate.relType === "runs_on"' in host
    assert 'edge.relType === "provides_service"' in host
    assert "linux_virtual_machine" in host
    assert "Execute" not in page
    assert "Helix" not in page


@pytest.mark.unit
def test_architecture_map_pans_and_zooms_without_grafana() -> None:
    page = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    mapping = (WEB / "app/noc/architecture-map.tsx").read_text(encoding="utf-8")
    layout = (WEB / "lib/architecture-layout.ts").read_text(encoding="utf-8")
    chrome = (WEB / "lib/architecture-chrome.ts").read_text(encoding="utf-8")
    assert "ArchitectureMap" in page
    assert "List view" in page
    assert "ImpactTree" in page
    assert "Zoom in" in mapping
    assert "Zoom out" in mapping
    assert "Move left" in mapping
    assert "Move right" in mapping
    assert "layoutArchitecture" in layout
    assert "elbowPath" in layout
    assert "IBM Plex Sans" in mapping
    assert "IBM Plex Mono" in mapping
    assert '<title>{`${node.display_id} ${node.name} ${node.ci_class}`}</title>' in mapping
    assert "<title>\n" not in mapping
    graph = (WEB / "app/noc/event-graph.tsx").read_text(encoding="utf-8")
    assert (
        '<title>{`${node.display_id} ${node.summary ?? ""} ${node.severity ?? ""}`}</title>'
        in graph
    )
    assert "<title>\n" not in graph
    assert 'stroke="var(--primary)"' in mapping
    assert "nodeChrome" in chrome
    assert "var(--primary-soft)" in chrome
    assert "layerTitle" in chrome
    assert "Business" in chrome
    assert "cytoscape" not in mapping.lower()
    assert "d3" not in mapping.lower()
    assert "grafana" not in mapping.lower() or "Not Grafana" in mapping
    assert "Execute" not in mapping
    assert "Helix" not in mapping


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
    assert "not grafana" in (WEB / "app/noc/page.tsx").read_text(encoding="utf-8").lower()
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
