# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 9 lab/pilot is on `main`.
The current slice is **Product UI** (NOC page without the intro paragraphs, ADR-0072)
on the existing API. This is not production activation and not Phase 10.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-UI-018, Product UI)

- Lab package version: `0.9.0-phase9` (aligned with OpenAPI; not a commercial SKU)
- Application chrome: dark labeled ink-navy sidebar, IBM Plex, light canvas; not Grafana
- `uv run python -m itsm_api.devseed` also writes synthetic Alpha/Beta rows for desk, NOC, catalog, and admin (mock connectors only)
- Service desk: `/desk` queue with a checkbox on each incident; icon buttons for take ownership, resolve with a reason, and cancel stay disabled until at least one incident is selected; close stays on the incident page after it is resolved; `/desk/new`, `/desk/{id}`; Problems: `/desk/problems` list, `/desk/problems/new`, `/desk/problems/{id}` edit/detail on the existing API; Changes: `/desk/changes` list/create/edit/detail
- NOC: `/noc` leaves off the intro paragraph and the poll note; view buttons are separate icons, and hover shows the current name (Event stream, Groups, Maintenance, Topology, Relationships, Root Cause, Impact, ITSM Records, Agents, Proposals, Replay, Remediation, Event test); open event stream with red critical rows in white text, orange major, lighter-orange minor, and yellow warning rows, severity in alphabetical order, a Technology column, and sortable headers for the loaded page; cleared and closed events leave this view; underlined ink-navy EVT- ids open that event's read; a Host column links the event to its configuration item, or to the virtual machine that item runs on; a checkbox on each open event selects one or more; icon buttons for take ownership, close, acknowledge, and suppress stay disabled until at least one event is selected; pan/zoom architecture map on Topology with ink-navy cards and class fills (status words stay) and a node title the server and client both render; Relationships view for event-to-event edges with a nested list fallback and the same single-string node title; Root Cause, Impact, ITSM Records, Agents, Proposals, Replay, Remediation, and Event test on the same desk/NOC surface; Event test posts one open alert for the class chosen in the dropdown; groups, maintenance windows, bounded CMDB impact tree (not Grafana)
- Catalog: `/catalog` offerings, `/catalog/{id}` published form submit, `/catalog/requests` track
- Admin: `/admin` overview, tenants, connectors, targets, policies, form revisions, audit
- Knowledge: search scores display as a percent, red under 25%, yellow under 50%, blue under 75%, and green from 75% upward; event read and incident detail leave hits at 50% or below off the page; `/knowledge` lists and searches published articles (Alpha seed includes 200 lab Windows articles, KB-WIN-*, 200 lab Linux articles, KB-LNX-*, 200 lab Kubernetes articles, KB-K8S-*, 200 lab Network articles, KB-NET-*, 200 lab Database articles, KB-DB-*, 200 lab iSeries articles, KB-ISE-*, 200 lab Middleware articles, KB-MDW-*, 200 lab Application articles, KB-APP-*, 200 lab Azure articles, KB-AZU-*, and 200 lab AWS articles, KB-AWS-*; synthetic, not certified vendor runbooks, not OI error catalogs; IBM i is not certified)
- Reports: `/reports` read-only ink-navy metric cards and one open-event trend from stored incidents, SLA timers, events, and Operational Intelligence (Tenant Alpha seed). Lab `GET /reports` is off the frozen OpenAPI file. Not Grafana. No graph vendor. `/reporting` redirects here.
- CMDB: `/cmdb` list with sortable columns, `/cmdb/new` create, `/cmdb/{id}` detail, `/cmdb/{id}/edit` against existing `/api/v1/cmdb/items`. Tenant Alpha seed adds Linux, Windows, AWS, and Azure virtual machines and containers, with named relationships on the detail page. Tenant is not a form field. CIs are flagged stale, not deleted. Topology maps stay on NOC. Not a live cloud inventory.
- Operator handbook: [docs/runbooks/operations.md](docs/runbooks/operations.md)
- Traceability: [docs/traceability.md](docs/traceability.md)
- Charter: [docs/runbooks/pilot.md](docs/runbooks/pilot.md). Gaps: [docs/pilot-gap-catalog.md](docs/pilot-gap-catalog.md)
- Events: `POST /events` maps optional UCEM aliases (`external_event_id`, `short_description`, uppercase severity) onto the existing body and stores `condition_fingerprint` / `extensions`; the unique fingerprint key is unchanged. Lab `POST /events/{id}/actions` closes, owns, acknowledges, or suppresses an event and stays off the frozen OpenAPI file.
- Operational definitions: Alpha seed imports 1695 unpublished draft rows from the 16 OI catalogs into `intelligence.*` (not `/knowledge` articles). `AUTO_REMEDIATION` is triage metadata only.
- Identification: `intelligence.assessments` ranks unpublished definitions with the spec 5.1 scorecard (coverage and margin gates). Mock LLM only; abstain when unavailable. Six scorecards stay independent. No identification HTTP route. Identification scores are not averaged into graph permission.
- Event graph: `events.relationships` stores many-to-many typed edges (spec §6). Inverse labels are derived views. An event may belong to multiple `events.graph_groups`. `GET /events/{id}?include=graph` carries the neighborhood.
- RCA / impact: `intelligence.root_cause_assessments` and `intelligence.impact_assessments` store ranked candidates and service impact from a CMDB topology snapshot. `events.record_links` associates incidents, problems, and changes without copying ticket status onto the event. `GET /events/{id}?include=rca,impact,itsm` carries those payloads. Identification scorecards are not RCA authority.
- Scheduled agents: `intelligence.agent_schedules` / `agent_runs` with leases, retries, cancellation, and budgets. Source changes become unpublished `intelligence.knowledge_proposals` with provenance. Replay/calibration stays shadow and does not change production weights. `GET /events/{id}?include=proposals,feedback` carries event-scoped rows. Lab collection paths are not in the frozen OpenAPI file.
- Remediation binding: high-confidence `AUTO_REMEDIATION` REVIEW/CONDITIONAL suggestions bind to the existing mocked execute path with G8 approval, lab target authorization, independent verification, retry cap, and rollback audit. Parent recovery and successful mocked execute do not auto-clear child events. `GET /events/{id}?include=remediation` carries event-scoped rows. Lab `/intelligence/remediations` paths are not in the frozen OpenAPI file.
- Hardening: `ITSM_OI_ENABLED=0` stops new OI writes without deleting observations. Lab search/export stay tenant-scoped and off the frozen OpenAPI file. Operator runbook: [docs/runbooks/operational-intelligence.md](docs/runbooks/operational-intelligence.md). No GPU. CI does not soak.
- `POST /executions` remains the Phase 5 gated lab mock path (R0/R1) and is **not** wired to a UI button
- Grafana/`obs` off; Valkey not deployed; no Helm; independent security review deferred (D93)
- Still not production activation. Do not start Phase 10. Do not claim ITIL, IBM i, or model correctness

Do not pass live hosts to `POST /executions`. Do not enable live execute.

## Lab setup

See [docs/runbooks/setup.md](docs/runbooks/setup.md). Short form:

```bash
cp .env.example .env   # fill local passwords; never commit .env
docker compose up -d postgres
uv sync --frozen --group dev
uv run alembic -c migrations/alembic.ini upgrade head
uv run python -m itsm_api.devseed
docker compose up -d
```

If [Task](https://taskfile.dev) is installed, `task seed` / `task reset` /
`task backup` / `task restore` / `task audit` / `task package` wrap the
runbook and packaging commands.

Probes:

- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/ready
- http://127.0.0.1:8000/metrics (loopback Prometheus text)
- http://127.0.0.1:3100/health (web shell)
- http://127.0.0.1:3100/desk (service desk; sign-in required)
- http://127.0.0.1:3100/desk/problems (problem list/create/edit; sign-in required)
- http://127.0.0.1:3100/desk/changes (change list/create/edit/detail; sign-in required)
- http://127.0.0.1:3100/noc (NOC; sign-in required; not Grafana)
- http://127.0.0.1:3100/catalog (catalog offerings; sign-in required)
- http://127.0.0.1:3100/admin (admin; tenant_admin; sign-in required)
- http://127.0.0.1:3100/reports (tenant metrics; sign-in required; not Grafana)
- http://127.0.0.1:3100/cmdb (CMDB items; sign-in required)

Reset: [docs/runbooks/reset.md](docs/runbooks/reset.md).
Backup/restore: [docs/runbooks/backup-restore.md](docs/runbooks/backup-restore.md).

## Tests

```bash
uv sync --frozen --group dev
uv run pytest -q
pnpm install --frozen-lockfile
pnpm web:typecheck
pnpm web:test
```

Integration tests need PostgreSQL on `127.0.0.1:5432` (Compose `postgres` or CI service).
Playwright + axe run unauthenticated in CI (`pnpm web:test`). Live Keycloak
stays skipped unless `ITSM_LIVE_WEB=1`.

## License

Apache License 2.0. See `LICENSE` and `NOTICE`.
