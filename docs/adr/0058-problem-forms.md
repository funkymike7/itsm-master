# ADR-0058 — Problem record forms

- **Status:** Accepted (Product UI, ITSM-PRB-002, 2026-12-05 America/Phoenix)
- **Context:** ITSM-PRB-001 shipped Problem records, known errors, linked
  incidents, and validated transitions on the API. The application shell
  left Problems as an honest sidebar stub at `/desk/problems` (ADR-0028).
  Owner asked for working lab list, create, edit, and detail forms matching
  existing desk/catalog ink-navy chrome. Execute stays mocked. OpenAPI stays
  `0.9.0-phase9`. There is no Phase 10.
- **Decision:**
  - Replace the Problems stub with `/desk/problems` (list + state filter),
    `/desk/problems/new` (create), and `/desk/problems/{id}` (detail, edit,
    transitions, incident link). Reuse `GET/POST /problems`,
    `GET/PATCH /problems/{id}`, `POST /problems/{id}/transitions`, and
    `POST /problems/{id}/incidents`.
  - Tenant comes from the verified session / `GET /me`, never a form field.
    Create uses `Idempotency-Key`. PATCH uses `If-Match` with
    `record_version`. State changes go through the existing server-side
    machine (`identified` → `closed`). Humans confirm root cause via
    `known_error` + `confirmed_cause`.
  - Chrome is distinctive ITSM Master ink-navy (`#1f4e79`) card headers,
    IBM Plex, `data-table`, and text + badge status. Not Grafana. No graph
    vendor. No Helix/BMC branding.
  - **No Execute control.** This UI does not call `POST /executions`.
  - Unauthenticated Playwright + axe covers `/desk/problems`,
    `/desk/problems/new`, and a detail path as sign-in walls. Live Keycloak
    stays skip unless `ITSM_LIVE_WEB=1`.
  - OpenAPI stays `0.9.0-phase9`. No DDL. Change remains a stub. Do not
    edit CMDB or Change form modules.
- **Consequences:** Problems is a working lab destination, not a stub.
  Changes stay a stub. Knowledge, `knowledge_corpus`, execution-coordinator,
  real connectors, and k8s/helm/terraform stay out of this slice. IBM i is
  not certified. Not Phase 10. Production activation needs a separate
  security-reviewed milestone.
