# ADR-0033 — NOC severity row washes

- **Status:** Accepted (Product UI, ITSM-UI-004, 2026-12-04 America/Phoenix)
- **Context:** The event stream listed severity as a badge only. The owner
  asked for row color by severity while keeping text readable. Brand
  chrome stays ink navy (ADR-0032). This is not Grafana.
- **Decision:**
  - Stream rows get a **light wash** plus a left bar from existing
    status tokens (critical, major/high, warning, minor, info).
  - Body type stays `#122033` on those washes (WCAG 2.2 AA, ≥4.5:1).
  - **Status and severity stay words** in the cells (`StatusBadge`).
    Color is not the only channel.
  - Hover must not replace the wash with the canvas fill.
  - No second brand hue. No charts. No Execute. OpenAPI stays
    `0.9.0-phase9`.
- **Consequences:** `/noc` stream is scannable by severity without a
  metric wall. Cleared events still show their severity wash and the
  word `cleared`. This is not Phase 10.
