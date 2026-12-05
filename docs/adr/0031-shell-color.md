# ADR-0031 — Shell color (same palette)

- **Status:** Accepted (Product UI, ITSM-UI-002, 2026-12-04 America/Phoenix)
- **Context:** ADR-0028 locked IBM Plex, ink navy `#1f4e79`, no card
  shadow, and no dark theme. Admin (ADR-0030) mounted on that chrome.
  The lab UI still read as a light gray shell. Owner asked for more
  color without a second product look.
- **Decision:**
  - Keep one accent: ink navy. Do not add a second brand hue. Do not
    invent a second chrome or palette. Canvas stays `#f5f7fa`.
  - Use navy on the existing top bar (`bg-primary` / white type) so the
    locked accent is visible chrome, not only a button fill.
  - Active sidebar items, table headers, page-title rails, and status
    badge fills use navy / the existing status tokens (text stays).
  - No card shadow. No dark canvas. No Grafana. No Execute control.
  - OpenAPI stays `0.9.0-phase9`. No DDL.
- **Consequences:** Signed-in and signed-out chrome share the same navy
  bar. WCAG contrast for white on `#1f4e79` holds. This is not Phase 10.
