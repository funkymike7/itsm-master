# ADR-0057 — Change forms UI

- **Status:** Accepted (Product UI, ITSM-CHG-002, 2026-12-05 America/Phoenix)
- **Context:** ADR-0028 mounted `/desk/changes` as an honest stub. Spec §5
  change enablement (standard / normal / emergency, authorization, window,
  plans) already exists on `POST/GET /changes`, `GET/PATCH /changes/{id}`,
  and `POST /changes/{id}/transitions` from ITSM-CHG-001. Owner asked to
  replace the stub with working lab list/create/edit/detail forms matching
  desk/catalog ink-navy chrome. Problem forms later landed as ADR-0058
  and CMDB forms as ADR-0059; this slice does not edit them. OpenAPI stays
  `0.9.0-phase9`. Execute stays mocked. There is no Phase 10.
- **Decision:**
  - Stay in `apps/web`. Replace the Changes stub; do not invent a second
    chrome or palette. Distinctive ITSM Master ink-navy (`#1f4e79`) card
    headers, IBM Plex, data-table thead wash, status as text + badge.
  - List: `GET /api/v1/changes` with optional `state` and `page[cursor]`.
  - Create: `POST /api/v1/changes` with `Idempotency-Key`. Required
    summary and change_type. Standard requires a documented change_model.
  - Detail: `GET /api/v1/changes/{id}` with activities, linked incidents,
    and validated transitions. Edit: `PATCH` with `If-Match`.
  - Tenant comes from the verified token / `GET /me`, never a form field.
    Body and query `tenant_id` are ignored by the existing API.
  - Urgency never bypasses authorization. Normal and emergency cannot skip
    `awaiting_approval`. Standard may preauthorize from assessed to
    authorized only with a documented change_model.
  - **No Execute control.** This UI does not call `POST /executions`.
    Grafana/`obs` stay off. OpenAPI stays `0.9.0-phase9`. No DDL.
  - Unauthenticated Playwright + axe covers `/desk/changes` and nested
    change routes. Live Keycloak stays skip unless `ITSM_LIVE_WEB=1`.
- **Consequences:** Changes is a working desk destination, not a stub.
  Problem forms stay on ADR-0058 and CMDB forms on ADR-0059; neither is
  edited here. Catalog form revisions, knowledge corpus,
  execution-coordinator, real connectors, and k8s/helm/terraform stay out
  of this slice. IBM i is not certified. Not Helix. Not Phase 10.
  Production activation needs a separate security-reviewed milestone.
