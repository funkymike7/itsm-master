# AGENTS

Governing spec: Project store `docs/itsm-master-specification.md` (copied into
architecture ADRs under `docs/adr/` for this repository).

Phase: **6 connectors.** Implement one domain task at a time. Do not add
platform adapters or live reads unless the current task says so.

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

ITSM-WIN-001: Windows mock adapter with a JEA-shaped diagnostic contract.
In-memory fixtures only. Execute stays compiled out. No WinRM, JEA session,
or PowerShell subprocess. Do not add Linux, Kubernetes, cloud, or IBM i
adapters. Do not enable live or unmanaged-target execute.
