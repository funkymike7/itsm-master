# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **8 hardening (ITSM-ISO-001).** Implement one domain task at a time.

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

ITSM-ISO-001: tenant isolation catalog with FORCE RLS on every tenant-owned
table including embeddings. Inventory cache, queue, and object-store prefixes
without adding Valkey, starting SeaweedFS, or enabling Grafana/`obs`.
Do not start SEC/RST/PERF/A11Y/AIE. Do not edit `apps/web`.
Do not enable live or unmanaged-target execute. Do not pass live hosts to
`POST /executions`.
