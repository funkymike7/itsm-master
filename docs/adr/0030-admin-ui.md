# ADR-0030 — Admin UI (product UI slice exit)

- **Status:** Accepted (Product UI, ITSM-ADM-001, 2026-12-04 America/Phoenix)
- **Context:** ADR-0028 mounted `/admin` as an honest stub. Spec §13 admin
  is tenants, users, groups, connectors, policies, AI routing, form/workflow
  designer, and audit. The contracted HTTP APIs for tenants, settings,
  connectors, targets, policies, catalog form revisions, and audit already
  exist on `main`. Catalog PR #55 is merged. This is the last screen area
  in the Product UI slice (D122).
- **Decision:**
  - Stay in `apps/web`. Replace the `/admin` stub on the existing sidebar
    chrome. Nested destinations (`/admin/tenants`, `/admin/connectors`,
    `/admin/targets`, `/admin/policies`, `/admin/forms`, `/admin/audit`)
    belong **inside** the Admin group. Do not invent a second chrome or
    palette.
  - Hide the Admin group unless `GET /me.roles` contains `tenant_admin`.
    Unauthenticated `/admin` is a sign-in wall. Signed-in non-admins who
    guess a URL see a denial, not the Keycloak console.
  - Tenants: `GET /api/v1/tenants` and `GET /tenants/{id}`. Settings use
    `PUT /tenants/settings/{key}` (no list-settings GET on this API). Lab
    operators still cannot mint a third real customer tenant.
  - Connectors and targets: list and detail. `POST …/test-connection` and
    diagnostics. Copy states that test-connection and diagnostics are
    **not** execute authorization. Live-read flags stay unset in default
    lab. **No live target create.**
  - Policies: list/detail of the bound revision. `POST /policies/evaluate`
    is a **dry-run** viewer (lab JSON input). It is not silent execute.
  - Forms: list catalog form revisions; publish drafts; test a sample
    payload. JSON Schema subset only. No form JS (D63/D115).
  - Audit: `GET /api/v1/audit/events` table with the filters the API
    already supports (cursor pagination). Extra filters stay client-side
    on the current page (D117).
  - Current subject from `GET /me` plus a static lab-user legend
    (`alpha.agent` / `alpha.admin` / `beta.agent`). **No** Keycloak user
    admin and **no** `/users` API (D104).
  - **Out:** AI routing admin (D105), workflow designer beyond forms
    (D119), execute / package promote / live target create (D106), SMTP,
    Grafana/`obs`, engineering workspace (D111).
  - Tenant comes from the verified token / `GET /me`, never a form field.
  - **No Execute control.** `POST /executions` is not called from the UI.
  - OpenAPI stays `0.9.0-phase9`. No DDL. Authenticated Playwright stays
    skip unless `ITSM_LIVE_WEB=1`.
- **Consequences:** Desk, NOC, catalog, and admin exist as lab product UI.
  Knowledge and reporting remain stubs. Engineering and executive remain
  absent. This is the Product UI slice exit, not Phase 10, not
  production, not ITIL/IBM i/model certification, and not an independent
  security review.
