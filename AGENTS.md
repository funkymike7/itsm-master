# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **7 advanced ITSM (ITSM-MAJ-001).** Implement one domain task at a time.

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

ITSM-MAJ-001: major-incident overlay on existing incidents. Commander,
cadence, timeline, communications records, PIR. Declare does not auto-P1
and does not authorize execute. Communications are record-only
(`delivered=false`); no SMTP/SMS/Slack send. Do not start assets, release,
forms, dashboards, or improvement. Do not enable live or unmanaged-target
execute. Do not pass live hosts to `POST /executions`. Do not edit
`apps/web`.
