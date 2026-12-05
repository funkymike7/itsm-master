# ADR-0062 — Sortable CMDB and event-stream columns

- **Status:** Accepted (Product UI, ITSM-UI-009, 2026-12-05 America/Phoenix)
- **Context:** The CMDB list and the NOC event stream show a page of
  rows from the existing list APIs. Those APIs have no sort parameter,
  and OpenAPI stays `0.9.0-phase9`. Operators need to reorder the
  loaded page by the visible columns. The lab web stays on port 3100.
- **Decision:** Column headers are links. The first click sorts the
  loaded rows ascending. The next click on the same column sorts
  descending. Severity order is critical, major, warning, minor, then
  info. Other columns use a numeric-aware text comparison. The API
  order stays in place until a column is chosen. Sort does not call a
  new route and does not change tenant selection.
- **Consequences:** A later page of a long list sorts only that page.
  IBM i is not certified. Not Phase 10.
