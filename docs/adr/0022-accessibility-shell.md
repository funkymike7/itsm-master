# ADR-0022 — Accessibility on the existing web shell

- **Status:** Accepted (Phase 8, ITSM-A11Y-001, 2026-12-03 America/Phoenix)
- **Context:** Spec §16/§17 require accessibility tests. `apps/web` is the
  Phase 1 sign-in / `/me` / health shell. Playwright smoke existed but CI
  only typechecked. Owner approved D75: existing `/` and `/health` only;
  no incident/NOC/executive/admin screens (D18/D26/D37/D55/D62 stand).
- **Decision:**
  - CI `web` job installs Chromium and runs Playwright unauthenticated.
    `@axe-core/playwright` scans `/` and `/health` with WCAG 2.2 AA tags.
    Serious and critical violations fail the job. Live Keycloak describe
    stays skipped unless `ITSM_LIVE_WEB=1`.
  - Keyboard: tab reaches Sign in and Health with a visible focus ring.
    `html lang="en"` stays. Small contrast and skip-link markup on the
    existing shell only.
  - No new domain UI. No Grafana. Execute path unchanged.
- **Consequences:** AI eval (AIE-001) can cite this axe job. Domain
  workspaces remain out of Phase 8.
