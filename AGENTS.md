# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **8 hardening (ITSM-A11Y-001).** Implement one domain task at a time.

Target: this repository (`funkymike7/itsm-master`).
Every change belongs to a `tasks/ITSM-*.yaml` manifest. CI rejects path drift.
Protected unless the current task lists them: `policies/`,
`services/execution-coordinator/`, `services/approvals/`, real connectors,
`infrastructure/kubernetes/`, `infrastructure/helm/`,
`infrastructure/terraform/`.

Tenant isolation is mandatory. Tenant comes from the verified token, never the body.
Execution connectors are mocked; live and unmanaged-target execute stay disabled.
No GPU. Optional Compose profiles stay off unless a task says otherwise.
Never expose secrets or real customer records to coding models.
Report tests actually run. Do not claim untested behavior works.

## Current task

ITSM-A11Y-001: Playwright + axe WCAG 2.2 AA on existing `/` and `/health`
only. CI runs unauthenticated a11y. Live Keycloak stays skipped unless
`ITSM_LIVE_WEB=1`. No incident/NOC/executive/admin screens. Do not start
AIE. Do not enable live or unmanaged-target execute. Do not pass live
hosts to `POST /executions`.
