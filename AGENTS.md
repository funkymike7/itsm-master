# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **8 hardening (ITSM-SEC-001).** Implement one domain task at a time.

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

ITSM-SEC-001: in-process rate limits, HMAC `POST /events/webhook`, concurrent
If-Match 412, IDOR 404 sweep, and a generated CycloneDX SBOM. JWT
`POST /events` stays unchanged. No Sigstore, Valkey, Grafana, or upload API.
Do not start RST/PERF/A11Y/AIE. Do not edit `apps/web`.
Do not enable live or unmanaged-target execute. Do not pass live hosts to
`POST /executions`.
