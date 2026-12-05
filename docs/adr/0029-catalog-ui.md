# ADR-0029 — Catalog self-service UI

- **Status:** Accepted (Product UI, ITSM-CAT-001, 2026-12-04 America/Phoenix)
- **Context:** ADR-0028 mounted `/catalog` and `/catalog/requests` as honest
  stubs on the sidebar chrome. Spec §13 self-service is catalog, request
  submit/track, and restricted knowledge search. The catalog, request, form,
  work-order, and knowledge APIs already exist on `main`.
- **Decision:**
  - Stay in `apps/web`. Replace catalog stubs; do not invent a second chrome
    or palette.
  - Offerings: `GET /api/v1/catalog/offerings` and offering detail. Render
    the **published** form revision only (`GET …/forms` then
    `GET …/forms/{revision}`). Draft/retired revisions are not submitted.
  - Submit: `POST /api/v1/requests` with `Idempotency-Key`. JSON Schema
    subset fields from the published revision. Executable expressions and
    remote `$ref` stay rejected (API already; UI refuses to render them).
  - Track: `GET /api/v1/requests`, request detail, `POST …/transitions`.
  - Knowledge search on the catalog page uses `POST /api/v1/knowledge/search`
    (the contracted operation; not a new GET). Results are **restricted**:
    no investigation traces, package diffs, execution logs, or other-tenant
    hits. Expired articles stay hidden (API).
  - Work orders: show links from request detail if the payload includes
    them. No separate work-order console.
  - Tenant comes from the verified token / `GET /me`, never a form field.
  - **No Execute control.** No SMTP. OpenAPI stays `0.9.0-phase9`. No DDL.
  - Authenticated Playwright stays skip unless `ITSM_LIVE_WEB=1`.
- **Consequences:** Catalog group nav already exists. Admin stays a stub
  (ITSM-ADM-001). Knowledge workspace authoring stays out (D114). This is
  not Phase 10, not production, not ITIL/IBM i/model certification.
