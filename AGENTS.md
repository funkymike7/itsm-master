# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **Product UI.** Implement one domain task at a time.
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

ITSM-KNW-010: 200 synthetic Application lab knowledge articles for Alpha
(`KB-APP-0001`–`KB-APP-0200`) on the existing read-only `/knowledge`
list, search, and detail. Not certified vendor runbooks and not OI
error catalogs. OpenAPI stays `0.9.0-phase9`. No Execute control.
Grafana/`obs` stays off. IBM i is not certified. Do not start admin.
Do not add SMTP. Do not enable live or unmanaged-target execute. Do
not pass live hosts to `POST /executions`. Do not claim ITIL, IBM i,
or model correctness. Do not start Azure or AWS corpora. Do not start
Phase 10.
