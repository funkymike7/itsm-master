# Lab/pilot charter

Phase 9 is a **controlled lab/pilot**, not production activation (spec §1,
§14, §16, §20). OpenAPI `0.9.0-phase9`. ADR-0024 (charter) and ADR-0025
(phase exit). Operator handbook: [operations.md](operations.md).
Traceability: [traceability.md](../traceability.md).

PLT, FBK, FIX, PKG, and OPS are the Phase 9 sequence. Do not start Phase 10.
Do not treat this charter as production activation.

## Operator

Michael Funke and designated lab users on this workstation. Do not onboard
real people or real customer records.

## Tenants

Synthetic only:

- `tenant-alpha`
- `tenant-beta`

Tenant comes from the verified JWT, never the request body.

## Allowed (mocked lab)

- Identity via lab Keycloak (or synthetic JWT in tests)
- Incidents, problems, changes, requests, CMDB, SLA, events, knowledge
- Dashboards and improvement **records** (not ROI)
- Restore drill (`task backup` / `task restore`)
- `POST /executions` on **R0/R1 lab mock fixtures only** (`ci-lab-workload`,
  `ci-lab-workload-r1`)
- Loopback probes: `/health`, `/ready`, `/metrics` (unauthenticated on
  loopback; production scrape must use auth)

## Forbidden

- Live hosts on `POST /executions` (including `lab-win-alpha` inventory ids)
- Unmanaged targets, host Docker socket, production routes or credentials
- Real customer data, secrets in issues, or production tickets in evals
- Enabling Compose `obs`, `objects`, or `connectors` in default CI
- Grafana / Loki / Prometheus **processes**
- Helm / Kubernetes / Terraform as the lab package
- Container registry push
- LLM shell access to managed targets; live model APIs
- Claiming ITIL, IBM i, or model correctness

## Feedback

Use GitHub issue forms (synthetic tenants only; no secrets or customer
records). These are reports, not authorization to enable live execute.

- Lab defect: [`.github/ISSUE_TEMPLATE/lab-defect.yml`](../../.github/ISSUE_TEMPLATE/lab-defect.yml)
- Isolation / execute-safety: [`.github/ISSUE_TEMPLATE/safety.yml`](../../.github/ISSUE_TEMPLATE/safety.yml)
- Docs gap: [`.github/ISSUE_TEMPLATE/docs.yml`](../../.github/ISSUE_TEMPLATE/docs.yml)
- Private lab vulnerabilities: [`SECURITY.md`](../../SECURITY.md)

Known gaps: [pilot-gap-catalog.md](../pilot-gap-catalog.md). No in-app
widget, telemetry, Slack, or SMTP. Independent security review is deferred
(D93).

## Walkthrough

`tests/integration/test_phase9_pilot.py` is the mocked closed loop: ingest
or create on tenant-alpha → knowledge search hides beta and expired → live
inventory execute denied → OpenAPI has no `/executions/live` → beta GET of
alpha ids is `404`.
