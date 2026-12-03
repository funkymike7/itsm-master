# Pilot known-gap catalog

Living list from inspecting `main` after PR #46 (AIE-001 / Phase 8 exit).
Every row has a tag: `closed-by-PLT-001`, `closed-by-FBK-001`,
`closed-by-FIX-001`, `closed-by-PKG-001`, `closed-by-OPS-001`,
`fix-in-FIX-001`, `feedback`, or `deferred-past-phase-9`. Frozen FIX-001
ids remain named below (closed by ITSM-FIX-001; they were tagged
`fix-in-FIX-001` before that PR). Packaging and ops rows were tagged
`feedback` before PKG-001 / OPS-001.

This catalog does not authorize live execute, Grafana/`obs`, Helm, or
loading customer records.

## Frozen FIX-001 defects

These four ids were the only defects ITSM-FIX-001 may fix unless the owner
adds more before that PR starts (D89). Closed by ITSM-FIX-001.

| Id | Area | Tag |
| --- | --- | --- |
| `FIX-PYTEST-DIRTY-DB` | Second `uv run pytest` on a seeded `itsm` database 409s (`migrated_database` is session-scoped) | `closed-by-FIX-001` |
| `FIX-ADR0003-COMPOSE-DRIFT` | ADR-0003 lists Valkey as default-on; compose has no Valkey. Optional profiles are named but absent from YAML | `closed-by-FIX-001` |
| `FIX-COMPOSE-COMMENTS` | `docker-compose.yml` still carries FOUND-004/006 header comments | `closed-by-FIX-001` |
| `FIX-SETUP-METRICS-DOC` | Setup runbook omits loopback `GET /metrics` (README already lists it) | `closed-by-FIX-001` |

## Inspection rows

| Id | Area | Present | Missing / weak | Tag |
| --- | --- | --- | --- | --- |
| `PLT-CHARTER` | Controlled lab/pilot | Compose lab, seed/reset, Phase 7/8 exit tests, charter, mocked closed-loop walkthrough | — | `closed-by-PLT-001` |
| `FBK-INTAKE` | Feedback | GitHub issue templates, `SECURITY.md` | No in-app widget, telemetry, Slack, or SMTP | `closed-by-FBK-001` |
| `FIX-PYTEST-DIRTY-DB` | Defects | Session-start truncate + reseed as `itsm_migrator`; second pytest-equivalent run does not 409 | — | `closed-by-FIX-001` |
| `FIX-ADR0003-COMPOSE-DRIFT` | Defects | ADR-0003 default-on matches YAML: postgres, keycloak, rabbitmq, api, web | Valkey still not deployed (D95) | `closed-by-FIX-001` |
| `FIX-COMPOSE-COMMENTS` | Defects | Default-lab header; connectors-profile note | — | `closed-by-FIX-001` |
| `FIX-SETUP-METRICS-DOC` | Defects | Setup runbook lists loopback `/metrics` (unauthenticated on loopback; production scrape must use auth) | — | `closed-by-FIX-001` |
| `PKG-COMPOSE-PACKAGE` | Packaging | CHANGELOG, lab package `0.9.0-phase9`, CI `docker compose build api web` (no login/push) | No registry publish (D88); no Helm (D86) | `closed-by-PKG-001` |
| `OPS-RUNBOOKS` | Operational docs | `docs/runbooks/operations.md`, `docs/traceability.md`, phase-exit tests | Independent security review deferred (D93); not production | `closed-by-OPS-001` |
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
