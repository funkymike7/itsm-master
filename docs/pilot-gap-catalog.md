# Pilot known-gap catalog

Living list from inspecting `main` after PR #46 (AIE-001 / Phase 8 exit).
Every row has a tag: `closed-by-PLT-001`, `fix-in-FIX-001`, `feedback`, or
`deferred-past-phase-9`. Frozen FIX-001 ids are named below.

This catalog does not authorize live execute, Grafana/`obs`, Helm, or
loading customer records.

## Frozen FIX-001 defects

These four ids are the only defects ITSM-FIX-001 may fix unless the owner
adds more before that PR starts (D89).

| Id | Area | Tag |
| --- | --- | --- |
| `FIX-PYTEST-DIRTY-DB` | Second `uv run pytest` on a seeded `itsm` database 409s (`migrated_database` is session-scoped) | `fix-in-FIX-001` |
| `FIX-ADR0003-COMPOSE-DRIFT` | ADR-0003 lists Valkey as default-on; compose has no Valkey. Optional profiles are named but absent from YAML | `fix-in-FIX-001` |
| `FIX-COMPOSE-COMMENTS` | `docker-compose.yml` still carries FOUND-004/006 header comments | `fix-in-FIX-001` |
| `FIX-SETUP-METRICS-DOC` | Setup runbook omits loopback `GET /metrics` (README already lists it) | `fix-in-FIX-001` |

## Inspection rows

| Id | Area | Present | Missing / weak | Tag |
| --- | --- | --- | --- | --- |
| `PLT-CHARTER` | Controlled lab/pilot | Compose lab, seed/reset, Phase 7/8 exit tests | Charter, mocked closed-loop walkthrough | `closed-by-PLT-001` |
| `FBK-INTAKE` | Feedback | CODEOWNERS, PR template, path-scope | No `.github/ISSUE_TEMPLATE/`, no `SECURITY.md` | `feedback` |
| `FIX-PYTEST-DIRTY-DB` | Defects | Isolation, 429/webhook/412, restore, load, axe, eval | Session-scoped seed leaves unique-key 409s | `fix-in-FIX-001` |
| `FIX-ADR0003-COMPOSE-DRIFT` | Defects | Default compose: postgres, keycloak, rabbitmq, api, web | ADR-0003 vs YAML drift | `fix-in-FIX-001` |
| `FIX-COMPOSE-COMMENTS` | Defects | Connectors-profile note | Stale FOUND-004/006 comments | `fix-in-FIX-001` |
| `FIX-SETUP-METRICS-DOC` | Defects | README lists `/metrics` | Setup runbook does not | `fix-in-FIX-001` |
| `PKG-COMPOSE-PACKAGE` | Packaging | Digest-pinned Dockerfiles, lockfiles, CycloneDX 1.6 | No CHANGELOG, no CI `docker compose build`, no image digest record | `feedback` |
| `OPS-RUNBOOKS` | Operational docs | setup, reset, backup-restore, dependency-audit | No operator handbook, no spec↔task↔test traceability | `feedback` |
| `UX-WORKSPACES` | UX (spec §13) | Sign-in / `/me` / `/health` + axe | No service-desk/NOC/executive/admin/self-service screens (D91) | `deferred-past-phase-9` |
| `SPEC-LAYOUT` | Spec §15 layout | Monolith + stub READMEs under `services/{ai-gateway,approvals,execution-coordinator}` | `apps/self-service`, `apps/admin`, extra services/packages, `infrastructure/{kubernetes,helm,terraform,observability}` | `deferred-past-phase-9` |
| `ATTACHMENTS` | Spec §2 leftover | — | Attachments, SeaweedFS profile `objects` off (D99) | `deferred-past-phase-9` |
| `NOTIFICATIONS` | Spec §2 leftover | — | Notifications / SMTP / SMS | `deferred-past-phase-9` |
| `P1-P2-PRACTICES` | Spec §2 leftover | Major incident, assets, release, forms, dashboards, improvement APIs | Availability/capacity/performance practice, information-security workflows, service continuity product, supplier/financial/portfolio | `deferred-past-phase-9` |
| `HELM-K8S` | Packaging | CODEOWNERS reserves empty paths | No Helm/k8s/terraform trees (D86) | `deferred-past-phase-9` |
| `GRAFANA-OBS` | Observability | Loopback `GET /metrics` | Grafana/Loki/Prometheus processes stay off (D87) | `deferred-past-phase-9` |
| `VALKEY` | Cache | In-process rate limits (D74) | Valkey not in compose (D95) | `deferred-past-phase-9` |
| `LIVE-EXECUTE` | Execute | R0/R1 lab mock; live inventory ids denied | Live/unmanaged-target execute stays disabled | `deferred-past-phase-9` |
| `LIVE-MODEL` | AI | Mock provider; fixture P/R ≠ correctness | Live-model eval (D92) | `deferred-past-phase-9` |
| `IBM-I` | Connectors | Skip-with-reason | IBM i certification | `deferred-past-phase-9` |
| `SEC-REVIEW` | Spec §14 | Lab hardening tests | Independent security review (D93) | `deferred-past-phase-9` |
| `PROD-RPO-RTO` | Spec §20 | Lab RPO/RTO = last `pg_dump` / Compose rebuild | Production RPO/RTO (D94) | `deferred-past-phase-9` |
| `SKUS` | Spec §18 | Apache-2.0 monolith | Commercial SKU splits (D97) | `deferred-past-phase-9` |
| `EXTRACT-SERVICES` | Architecture | ADR-0002 in-process stubs | Extract AI gateway / execution coordinator (D96) | `deferred-past-phase-9` |
| `REGISTRY-PUSH` | Packaging | Local Dockerfiles | GHCR/Docker Hub publish (D88) | `deferred-past-phase-9` |
