# ADR-0036 — NOC pan/zoom architecture map

- **Status:** Accepted (Product UI, ITSM-UI-007, 2026-12-04 America/Phoenix)
- **Context:** Topology was an indented CMDB impact list (D121). The
  owner asked for a dynamic view of relationships at all levels with
  zoom in/out and pan. Grafana/`obs` stays off.
- **Decision:**
  - Reopen D121 for this slice: `/noc` Topology shows an **SVG map** of
    the existing `GET /cmdb/items/{id}/impact` forest.
  - Zoom and pan are local (buttons, wheel, drag, arrow keys). No new
    graph vendor. No websocket. Not Grafana.
  - Node **display_id, name, and ci_class stay words**. Not color-only.
  - The nested list remains under **List view** for the same payload.
  - No Execute control. OpenAPI stays `0.9.0-phase9`.
- **Consequences:** Topology is still bounded by the API `max_depth`.
  This is not a live mesh and not Phase 10.
