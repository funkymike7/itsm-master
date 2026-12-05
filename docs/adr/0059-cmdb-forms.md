# ADR-0059 — CMDB create, edit, and detail lab forms

- **Status:** Accepted (Product UI, ITSM-CMDB-002, 2026-12-05 America/Phoenix)
- **Context:** ITSM-CMDB-001 shipped `/cmdb/items` and `/cmdb/relationships`
  with FORCE RLS and JWT tenant GUC. Product UI later added desk, catalog,
  and admin forms plus a NOC topology map of `GET /cmdb/items/{id}/impact`.
  There was no lab workspace to create or edit configuration items. Owner
  asked for working CMDB create/edit/detail forms matching existing
  ink-navy chrome. Execute stays mocked. OpenAPI stays `0.9.0-phase9`.
  There is no Phase 10. Change forms (PR #85) and Problem forms (PR #86)
  claimed ADR-0057 in parallel; Problem moves to ADR-0058. This CMDB
  slice uses ADR-0059 and does not edit Problem or Change modules.
- **Decision:**
  - Add `/cmdb` list, `/cmdb/new` create, `/cmdb/{id}` detail, and
    `/cmdb/{id}/edit` against the existing items API. Tenant comes from
    the verified session / `GET /me`, never a form field. Body
    `tenant_id` is stripped by the shared API client.
  - Create uses `POST /api/v1/cmdb/items` with `Idempotency-Key`. Edit
    uses `PATCH` with `If-Match`. CIs are flagged `stale` rather than
    deleted (`DELETE` remains 405).
  - Chrome is distinctive ITSM Master ink-navy: labeled sidebar, IBM
    Plex, navy card headers and table heads, always-visible CI id
    underlines. Status is text plus badge, never color-only. Topology
    maps stay on NOC. This UI is not Grafana and does not add a graph
    vendor.
  - **No Execute control.** `POST /executions` is not called from CMDB
    forms. Live and unmanaged-target execute stay disabled.
  - Unauthenticated Playwright + axe covers `/cmdb`, `/cmdb/new`,
    `/cmdb/{id}`, and `/cmdb/{id}/edit` as sign-in walls. Live Keycloak
    stays skip unless `ITSM_LIVE_WEB=1`.
  - OpenAPI stays `0.9.0-phase9`. No DDL. No contract rewrite.
- **Consequences:** CMDB is a working lab destination, not a stub.
  This slice does not edit Problem or Change modules. Knowledge corpus,
  execution-coordinator, real connectors, and k8s/helm/terraform stay
  out of this slice. IBM i is not certified. Not Phase 10. Production
  activation needs a separate security-reviewed milestone.
