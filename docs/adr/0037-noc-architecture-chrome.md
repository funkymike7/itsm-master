# ADR-0037 — NOC architecture map distinctive chrome

- **Status:** Accepted (Product UI, ITSM-UI-008, 2026-12-04 America/Phoenix)
- **Context:** ADR-0036 added a pan/zoom SVG of `GET /cmdb/items/{id}/impact`.
  The owner said the Topology map looked boring: white cards, thin gray
  lines, no ITSM Master chrome.
- **Decision:**
  - Keep the same bounded impact payload, zoom/pan (buttons, wheel, drag,
    keys), and nested **List view**. No new graph vendor. Not Grafana.
  - Node cards use **ink-navy** (`#1f4e79` / `--primary`) headers with
    white IBM Plex Mono ids. Body fills come from the locked palette by
    class (`--primary-soft`, `--muted`, `--card`). Class and layer stay
    **words**. Not color-only. No second brand hue (ADR-0032).
  - Relationship lines are ink-navy elbows with a marker. Layout is
    left-to-right by layer so the wide canvas shows all levels.
  - No Execute control. OpenAPI stays `0.9.0-phase9`.
- **Consequences:** Topology still stops at API `max_depth`. This is not
  a live mesh, not Helix, and not Phase 10.
