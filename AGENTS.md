# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **Product UI (ITSM-OI-002).** Implement one domain task at a time.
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

ITSM-OI-002: import the 16 Operational Intelligence error catalogs as
unpublished operational definitions (Alpha seed, draft lifecycle). Not
`/knowledge` articles. Not Application KB. AUTO_REMEDIATION is triage
metadata only; never Execute. OpenAPI stays `0.9.0-phase9`. No new
routes. Grafana/`obs` stays off. Do not enable live or unmanaged-target
execute. Do not pass live hosts to `POST /executions`. Do not claim
ITIL, IBM i, or model correctness. Do not start identification/RCA or
Azure/AWS KB. Do not start Phase 10.
