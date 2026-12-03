# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **5 governed remediation.** Implement one domain task at a time. Do not
add the mock SDK, policy, approvals, or a runner unless the current task says so.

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

ITSM-REM-001: immutable remediation package registry.
POST /packages and POST /packages/{id}/revisions store spec §9 files with
SHA-256 digests. Revisions are insert-only. Seeded R0 lab template is inert.
POST /executions stays 403. Do not start SDK, policy, approvals, or the runner.
