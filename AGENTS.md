# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **9 exit (ITSM-OPS-001).** Implement one domain task at a time.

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

ITSM-OPS-001: operator handbook, spec↔task↔test traceability, and Phase 9
exit tests. OpenAPI `0.9.0-phase9`. Independent security review stays
deferred (D93). This is still not production activation. Do not add Helm,
Grafana, domain UI, or live-model eval. Do not enable live or
unmanaged-target execute. Do not pass live hosts to `POST /executions`.
Do not claim ITIL, IBM i, or model correctness. Do not start Phase 10.
