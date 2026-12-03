# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **4 AI / knowledge.** Implement one domain task at a time. Do not
add drafts, LiteLLM, or real connectors unless the current task says so.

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

ITSM-KNW-002: grounded drafts and solution review (Phase 4 exit).
POST /knowledge/drafts and POST /solutions generate one draft with
citations and uncertainty, or recommend an existing published article.
POST /solutions/{id}/reviews records documentation decisions.
Publication is not execution authorization. POST /executions stays 403.
Do not start Phase 5 or remediation.
