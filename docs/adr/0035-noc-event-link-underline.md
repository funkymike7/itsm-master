# ADR-0035 — NOC event IDs look like links

- **Status:** Accepted (Product UI, ITSM-UI-006, 2026-12-04 America/Phoenix)
- **Context:** ADR-0034 made EVT- ids `<a>` tags. At rest they still
  matched body type (no underline, same `#122033`), so they did not
  look clickable. This is not Grafana.
- **Decision:**
  - Stream EVT- ids and Group links use **ink-navy plus a standing
    underline** (`text-primary underline`). Hover darkens; it does not
    invent the underline.
  - The washed row stays inert. Status and severity stay words.
  - No second brand hue. OpenAPI stays `0.9.0-phase9`.
- **Consequences:** Clickability is visible without color-only. Not
  Phase 10. Not Grafana.
