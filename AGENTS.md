# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **4 AI / knowledge.** Implement one domain task at a time. Do not
add investigations, drafts, LiteLLM, or real connectors unless the current
task says so.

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

ITSM-KNW-001: hybrid search over published knowledge (FTS + pgvector +
exact error codes). Create articles as draft; lab seed inserts published
fixtures. Do not start investigations or drafts generation. POST
/executions stays 403. The approvals service stays unused.
