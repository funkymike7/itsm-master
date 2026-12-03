# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **1 Foundation only.** Do not implement Phase 2+ domains
(incidents, problems, changes, requests, CMDB, AI, real connectors).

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

ITSM-FOUND-001: repository skeleton, loopback Compose PostgreSQL with RLS,
FastAPI `/health` and `/ready`, two synthetic tenants, and a cross-tenant
denial test. Keycloak, Next.js, audit, outbox, and RabbitMQ are later FOUND tasks.
