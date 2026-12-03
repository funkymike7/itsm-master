# ADR-0026 — Product UI on the existing API (service desk)

- **Status:** Accepted (Product UI, ITSM-DSK-001, 2026-12-03 America/Phoenix)
- **Context:** Spec §13 names service-desk, NOC, catalog, admin, engineering,
  and executive workspaces. Phases 2–9 kept `apps/web` as sign-in / `/me` /
  health (D18/D26/D37/D55/D62/D75/D91). Owner approved Product UI defaults
  D100–D121 after Phase 9 exit. Grafana/`obs` stays off. Execute stays
  mocked.
- **Decision:**
  - Product UI stays in `apps/web` (D101). First PR is the service desk:
    queue, create, incident detail, shared chrome.
  - Tenant comes from the verified session / `GET /me`, never a form field.
  - Status is text + badge, never color-only. SLA text is joined from
    `GET /sla/timers`.
  - Knowledge/AI on incident detail is a suggestion panel. It is not
    authorization and not an engineering workspace (D111 deferred).
  - **No Execute control.** `POST /executions` is not called from the UI
    (D106). Live and unmanaged-target execute stay disabled.
  - Unauthenticated Playwright + axe covers `/desk` and `/desk/new` as
    sign-in walls (D107). Live Keycloak stays skip unless `ITSM_LIVE_WEB=1`.
  - OpenAPI stays `0.9.0-phase9` (D109). No DDL.
  - NOC, catalog, and admin nav items are visible but disabled until those
    tasks. Engineering and executive stay out.
- **Consequences:** D91 is replaced for the desk slice. D75 axe expands to
  desk routes. Later PRs (NOC/CAT/ADM) reuse chrome from this ADR. This is
  not Phase 10, not production, not ITIL/IBM i/model certification.
