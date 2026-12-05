# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **Product UI (ITSM-RPT-001).** Implement one domain task at a time.
This is not Phase 10. Spec §16 has no Phase 10.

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

ITSM-RPT-001: lab tenant reports first slice. Working `/reports` page of
read-only metric cards and one trend from stored incidents, SLA timers,
events, and Operational Intelligence, seeded from Tenant Alpha.
Distinctive ITSM Master ink-navy chrome. Not Grafana as product UI. No
graph vendor. OpenAPI stays `0.9.0-phase9`. Lab `GET /reports` and
`GET /dashboards/executive?include=reports` are not added to the frozen
yaml. FORCE RLS on `reporting.lab_daily_metrics`. Tenant from JWT GUC
only. Execute stays mocked. Do not enable live or unmanaged-target
execute. Do not pass live hosts to `POST /executions`. Do not claim
ITIL, IBM i, or model correctness. Do not edit `knowledge_corpus` or
`/knowledge`. Do not start Phase 10. Production activation needs a
separate security-reviewed milestone.
