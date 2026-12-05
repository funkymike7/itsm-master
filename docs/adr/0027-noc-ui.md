# ADR-0027 — NOC workspace on the existing API

- **Status:** Accepted (Product UI, ITSM-NOC-001, 2026-12-03 America/Phoenix)
- **Context:** ADR-0026 landed the service desk. Spec §13 NOC is event
  stream, correlated groups, topology, maintenance and impact. D18 is
  reopened. Grafana/`obs` stays off (D113). Topology is a bounded list/tree
  (D121).
- **Decision:**
  - `/noc` in `apps/web` reads `GET /events`, `/events/groups`,
    `/events/windows`, `/cmdb/items/{id}/impact`, `/services/{id}/health`.
  - Refresh is a GET of the same page. There is no websocket and no Grafana.
  - Status is text + badge. Event API statuses are `open`/`cleared`; missing
    values render as `unknown`.
  - Linked incidents open `/desk/{id}`. No Execute control. No live host.
  - Unauthenticated `/noc` is a sign-in wall with axe in default CI.
  - OpenAPI stays `0.9.0-phase9`. No DDL. Catalog and admin stay later tasks.
- **Consequences:** D18 is replaced for this slice. D75 axe includes `/noc`.
  This is not Phase 10, not production, not ITIL/IBM i/model certification.
