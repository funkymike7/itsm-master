# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **Product UI (ITSM-UI-010).** Implement one domain task at a time.
This is not Phase 10. Spec §16 has no Phase 10.

Target: this repository (`funkymike7/itsm-master`).
Every change belongs to a `tasks/ITSM-*.yaml` manifest. CI rejects path drift.
Protected unless the current task lists them: `policies/`,
`services/execution-coordinator/`, `services/approvals/`, real connectors,
`infrastructure/kubernetes/`, `infrastructure/helm/`,
`infrastructure/terraform/`.

Lab web listens on http://127.0.0.1:3100 (ITSM-WEB-001). Leave port 3000 free.

Tenant isolation is mandatory. Tenant comes from the verified token, never the body.
Execution connectors are mocked; live and unmanaged-target execute stay disabled.
No GPU. Optional Compose profiles stay off unless a task says otherwise.
Never expose secrets or real customer records to coding models.
Report tests actually run. Do not claim untested behavior works.

## Current task

ITSM-UI-010: Stronger event-stream severity colors. Critical is
red, major is orange, minor is a lighter orange, and warning is
yellow. The open stream sorts severity alphabetically, so warning is
last, and cleared or closed events leave that view. Status and
severity stay words. Tenant from JWT
GUC only. OpenAPI stays `0.9.0-phase9`. The lab web stays on port
3100. No live collectors. No GPU. No Grafana. No graph vendor. IBM i
is not certified. Do not start Phase 10. Production activation needs
a separate security-reviewed milestone.
