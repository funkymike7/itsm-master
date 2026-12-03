# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **9 pilot (ITSM-FBK-001).** Implement one domain task at a time.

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

ITSM-FBK-001: GitHub issue templates and SECURITY.md for lab defects,
isolation/execute-safety reports, and docs gaps. Synthetic tenants only.
No in-app widget, telemetry, Slack, or SMTP. Do not start FIX/PKG/OPS.
Do not enable live or unmanaged-target execute. Do not pass live hosts
to `POST /executions`. Do not claim ITIL, IBM i, or model correctness.
