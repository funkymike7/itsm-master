# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **Product UI (ITSM-OI-009).** Implement one domain task at a time.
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

ITSM-OI-009: Estate technology events and the NOC Event test. Seed
Tenant Alpha alerts on the device estate, with causal edges, stored
root cause, and impact. The Event test dropdown posts one open alert
for the selected class through the existing events API. Tenant from
JWT GUC only. OpenAPI stays `0.9.0-phase9`. Execute stays mocked. No
live collectors. No GPU. No Grafana. No graph vendor. IBM i is not
certified. The lab web stays on port 3100. Do not start Phase 10.
Production activation needs a separate security-reviewed milestone.
