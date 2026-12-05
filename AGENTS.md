# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **Product UI (ITSM-KNW-013).** Implement one domain task at a time.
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

ITSM-KNW-013: Knowledge confidence on events and incidents. A
hit shows a confidence percent from the existing search score.
Hits at 50% or below stay off those views. Articles that remain
are red under 25%, yellow under 50%, blue under 75%, and green
from 75% upward. Lab articles share the seeded summaries so a
coinciding search can clear 50%. Tenant from JWT GUC
only. OpenAPI stays `0.9.0-phase9`. The lab web stays on port
3100. No live collectors. No GPU. No Grafana. No graph vendor. IBM i
is not certified. Do not start Phase 10. Production activation needs
a separate security-reviewed milestone.
