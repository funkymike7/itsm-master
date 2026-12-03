# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **3 CMDB / SLA / events.** Implement one domain task at a time. Do not
add SLA, events, AI, or real connectors unless the current task says so.

Target: this repository (`funkymike7/itsm-master`).
Every change belongs to a `tasks/ITSM-*.yaml` manifest. CI rejects path drift.
Protected: `policies/`, `services/execution-coordinator/`, `services/approvals/`,
real connectors, `infrastructure/kubernetes/`, `infrastructure/helm/`,
`infrastructure/terraform/`.

Tenant isolation is mandatory. Tenant comes from the verified token, never the body.
Execution connectors are mocked; state-changing execute is disabled.
No GPU. Optional Compose profiles stay off unless a task says otherwise.
Never expose secrets or real customer records to coding models.
Report tests actually run. Do not claim untested behavior works.

## Current task

ITSM-EVT-003: correlate by bounded CI topology, time window, and explicit
rules. Maintenance windows suppress matching events without dropping raw.
Flapping reuses the group. Independent criticals are not suppressed.
Outbox `event.correlated` / `event.cleared`. Do not create incidents.
The approvals service stays unused.
