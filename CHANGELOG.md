# Changelog

Lab package for `funkymike7/itsm-master`. Apache-2.0. This is **not** a
commercial SKU (spec §18) and **not** production activation.

Lab package version: `0.9.0-phase9` (aligned with OpenAPI `info.version`).

## [Unreleased]

None. Phase 9 lab/pilot exit is `0.9.0-phase9`. Still not production
activation. No Phase 10.

## [0.9.0-phase9] - 2026-12-03

Phase 9 lab/pilot (America/Phoenix). Live and unmanaged-target execute
stay disabled. Grafana/`obs` stays off. No Helm. No registry publish.
Independent security review is deferred (D93).

- PLT-001: charter, gap catalog, mocked closed-loop walkthrough
- FBK-001: GitHub issue templates and SECURITY.md
- FIX-001: pytest dirty-DB cleanup, ADR-0003 vs compose, setup `/metrics`
- PKG-001: Compose `api`/`web` image build in CI without registry push
- OPS-001: operator handbook, spec↔task↔test traceability, phase-exit tests

## Phases 1–8 (main through AIE-001 / PR #46)

Not separately versioned. Snapshot of `main` after Phase 8 exit:

- Phase 1 FOUND: Compose lab, shared-DB RLS, append-only audit, OpenAPI 3.1, RFC 9457
- Phase 2: incidents, problems, changes, catalog, CMDB, SLA, events
- Phase 3: mock AI gateway, knowledge, remediation SDK, policy, approvals
- Phase 4–5: investigations, packages, gated `POST /executions` (R0/R1 lab mock)
- Phase 6: connector registry (Windows/Linux/k8s/cloud; IBM i skip-with-reason)
- Phase 7: major incident, assets, releases, forms, dashboards, improvement
- Phase 8: isolation catalog, 429/HMAC/412, restore drill, lab load, axe, eval harness

Do not claim ITIL, IBM i, or model correctness.
