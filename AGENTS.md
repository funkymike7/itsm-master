# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **9 pilot (ITSM-FIX-001).** Implement one domain task at a time.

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

ITSM-FIX-001: frozen lab-operator defects (pytest dirty-DB 409s,
compose/ADR drift, setup `/metrics` doc). Unique keys / targeted
cleanup, not `compose down -v` on every test. Do not DISABLE RLS.
Do not add attachments, notifications, Valkey, SeaweedFS, or domain UI.
Do not start PKG/OPS. Do not enable live or unmanaged-target execute.
Do not pass live hosts to `POST /executions`. Do not claim ITIL, IBM i,
or model correctness.
