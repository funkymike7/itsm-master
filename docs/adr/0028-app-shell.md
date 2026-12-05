# ADR-0028 — Product UI application shell

- **Status:** Accepted (Product UI, ITSM-UI-001, 2026-12-04 America/Phoenix)
- **Context:** ADR-0026/0027 shipped desk and NOC under a top header and
  default slate tokens. Owner locked a polished enterprise SaaS tone and a
  persistent left sidebar, then accepted D122 and D124–D135. Grafana/`obs`
  stays off. Execute stays mocked.
- **Decision:**
  - Shared chrome is a two-pane shell in `apps/web`: top bar plus a
    labeled left sidebar of grouped ITSM areas (Work, Operations, Catalog,
    Knowledge, Reporting, Admin, Utility).
  - Nav items the caller cannot use are **hidden**, not disabled. Permitted
    but unbuilt destinations are honest stub routes.
  - Tokens: self-hosted IBM Plex Sans/Mono (SIL OFL), ink navy `#1f4e79`,
    no card shadow, no dark theme. Status stays text plus optional hue.
  - Tenant comes from the verified session / `GET /me`, never a form field.
  - **No Execute control.** `POST /executions` is not called from the UI.
  - Signed-out chrome is Sign in + Health only. Copy states this is not
    Grafana.
  - OpenAPI stays `0.9.0-phase9`. No DDL. Catalog and admin **screens**
    stay later tasks (stubs only).
- **Consequences:** D100/D116 are replaced for chrome (D122). D75 axe
  includes stub routes. CAT-001 and ADM-001 mount on this shell. This is
  not Phase 10, not production, not ITIL/IBM i/model certification.
