# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **Product UI (ITSM-OI-005).** Implement one domain task at a time.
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

ITSM-OI-005: stored RCA and impact assessments, CMDB topology
snapshots, and event-to-ITSM record links with independent
lifecycles. OpenAPI stays `0.9.0-phase9`. Prefer
`GET /events/{id}?include=rca,impact,itsm`. Identification
scorecards are not RCA authority. Grafana/`obs` stays off. No graph
vendor. Execute stays mocked. Do not enable live or unmanaged-target
execute. Do not pass live hosts to `POST /executions`. Do not claim
ITIL, IBM i, or model correctness. Do not start OI-006/007/008. Do
not edit `knowledge_corpus` or `/knowledge`. Do not start Phase 10.
