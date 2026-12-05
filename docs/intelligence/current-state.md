# Operational Intelligence — Phase 0 current state

Date: 2026-12-04 (America/Phoenix)
Status: **Phase 0 approved; Phase 1 adapter is ITSM-OI-001**
Governing product spec: project store `docs/itsm-master-specification.md`
Field mapping: `docs/intelligence/field-mapping.md`
Target repository: `funkymike7/itsm-master`
OpenAPI contract: `0.9.0-phase9` (frozen; this slice does not edit it)

Phase 0 mapped the Operational Intelligence spec onto the existing product.
Owner review: all recommended defaults accepted. Catalog files stay out of
this slice (Phase 2). Existing event ingest, knowledge, CMDB, incidents, AI
gateway, and mocked execution stay in place. Nothing here claims the product
already has AIOps.

---

## 1. Current-state architecture

ITSM Master is a modular monolith: FastAPI (`apps/api`) + Next.js 16 UI
(`apps/web`) + PostgreSQL (Alembic migrations `0001`–`0031`) + Keycloak.
Tenant isolation is FORCE RLS; tenant comes from the verified token, never the
request body. Execution connectors are mocked. Live and unmanaged-target
execute stay disabled. There is no GPU. Embeddings are hash-to-vector (768).
The AI gateway is an in-process mock provider (`ITSM-AI-001`); live LLM kinds
fail closed.

```mermaid
flowchart TD
  sources[Monitoring tools and apps] --> ingest[POST /events /webhook /batch]
  ingest --> raw[events.raw immutable]
  raw --> norm[events.normalized]
  norm --> dedup[Unique tenant+source+fingerprint]
  dedup --> groups[events.correlation_groups]
  groups --> enrich[One incident per group]
  cmdb[cmdb.items + relationships] --> enrich
  enrich --> incident[incident.incidents]
  uiNoc[NOC stream / groups / windows / topology] --> ingest
  uiKnow[/knowledge search] --> knw[knowledge.articles + revisions]
  knw --> emb[knowledge.embeddings vector 768]
  knw --> codes[knowledge.error_codes]
  ai[ai.providers mock] --> invest[ai.investigations]
  auto[automation.* mocked execute] -.->|disabled live| targets[Connectors]
```

### What already exists (reuse; do not replace)

| Domain | What is live | Owner module |
|---|---|---|
| Event ingest | `POST /events`, `/events/webhook` (HMAC), `/events/batch` (max 100) | `modules/events` |
| Observations | `events.raw` insert-only; `REVOKE UPDATE, DELETE` | Event Management |
| Operational event | `events.normalized` with fingerprint, occurrence_count, last_seen | Event Management |
| Dedup | Unique `(tenant_id, source, fingerprint)`; delivery idempotency keys | Event Management |
| Correlation | Groups + members (one group per event), maintenance windows, flap count | Event Management |
| Incident link | One incident per eligible correlation group (`0014`) | Incident |
| CMDB | Items, directed relationships, impact graph, service health | CMDB |
| Knowledge | Versioned articles, hybrid search, error-code index, draft review | Knowledge |
| AI | Mock provider, invocation log, investigations | Intelligence (gateway only) |
| Remediation | Approval policies + mocked executions | Remediation |
| Outbox | Transactional outbox (`0004`) | Platform |
| UI | Desk, NOC (stream/groups/windows/topology), `/knowledge`, catalog, admin | Product UI |

### What does not exist yet

- Universal Common Event Model as a first-class schema
- Event lifecycle commands (acknowledge, assign, close, reopen, suppress)
- Event-to-event relationship graph (many-to-many typed edges)
- Operational *definitions* (staging catalog distinct from published articles)
- Identification pipeline with six independent scorecards
- Root-cause / impact assessments as stored records
- Scheduled knowledge-discovery agents
- Event console columns the OI spec lists (host, instance, metric, identification score)
- Any live LLM, live execute, Grafana product UI, or GPU embeddings

### Knowledge vs OI catalogs (do not conflate)

Published `/knowledge` articles (`ITSM-KNW-003`–`008` on main; `ITSM-KNW-009`
middleware is PR #72, unmerged at audit time) are **lab narratives**: 200
articles per platform, `lab_published=True`, titles like “lab httpd front door
is down”. They are not the OI pipe-delimited catalogs.

OI catalogs are **unverified identification hypotheses**:
`PLATFORM|ERROR_CODE|MESSAGE_PATTERN|CATEGORY|DEFAULT_SEVERITY|PROBABLE_CAUSE|RECOMMENDED_ACTION|AUTO_REMEDIATION`.
Spec §4: seed entries cannot independently trigger actions. Import them into
staging definitions, not as published knowledge articles.

---

## 2. Catalog inventory (actual files)

Each `*_list.txt` includes a column-header row inside `BEGIN_RECORDS`. Parsed
data rows (header skipped) match the spec table exactly. Field count is 8 on
every data row. Repeat import must skip the header and hash the data rows.

| Seed file | Spec count | Data rows | Header row |
|---|---:|---:|---|
| `DB_list.txt` | 350 | 350 | yes |
| `ai_llm_list.txt` | 55 | 55 | yes |
| `backup_list.txt` | 42 | 42 | yes |
| `cicd_list.txt` | 48 | 48 | yes |
| `cloud_list.txt` | 49 | 49 | yes |
| `container_list.txt` | 48 | 48 | yes |
| `hardware_list.txt` | 39 | 39 | yes |
| `linux_list.txt` | 56 | 56 | yes |
| `middleware_list.txt` | 383 | 383 | yes |
| `monitoring_list.txt` | 49 | 49 | yes |
| `network_list.txt` | 49 | 49 | yes |
| `security_list.txt` | 44 | 44 | yes |
| `storage_list.txt` | 45 | 45 | yes |
| `unix_list.txt` | 38 | 38 | yes |
| `virtualization_list.txt` | 36 | 36 | yes |
| `windows_list.txt` | 364 | 364 | yes |
| **Total** | **1695** | **1695** | 16 header rows |

`AUTO_REMEDIATION` on data rows: NO 506, REVIEW 645, CONDITIONAL 544.
`DEFAULT_SEVERITY` on data rows: WARNING 848, MAJOR 665, INFO 131, CRITICAL 51.
No MINOR or UNKNOWN in the seed.

`PLATFORM` in these files is a **product/component label** (e.g. “Apache Kafka
/ Confluent”, “Microsoft Entra ID / AADSTS”), not the knowledge UI enum
(`windows|linux|kubernetes|network|database|iseries|middleware`). Import must
keep a family mapping table; do not stuff vendor product strings into
`knowledge.revisions.platform`.

Catalog notes that must not become product claims:

- `unix_list.txt` includes platform `IBM i`. IBM i is not certified.
- `monitoring_list.txt` includes `BMC PATROL / Helix Operations Management`.
  That is a source-product label in a lab catalog, not product branding.
  Helix/The Candidate stay out of this product.

---

## 3. Exact schema mapping (summary)

Full matrix: `docs/intelligence/field-mapping.md`.

### Events

| UCEM (OI §3) | Existing column / API | Gap |
|---|---|---|
| event_id | `events.normalized.id` UUID | none |
| event_number | `display_id` | none |
| tenant_id | `tenant_id` from JWT/HMAC | never from body |
| external_event_id | `external_id` | none |
| event_class | `event_class` free text | no METRIC/LOG/… enum |
| fingerprint | SHA-256 of `{source, external_id, event_class, resource}` | **includes external_id**; OI condition fingerprint must not |
| occurrence_count, last_seen | columns from `0012` | none |
| observed / received timestamps | `observed_at`, `received_at` | missing first/last occurrence split (last_seen ≈ last) |
| severity | `critical\|major\|minor\|warning\|info` | missing `unknown`, `ok`; stored lowercase |
| status / condition_state | `open\|cleared` only | no ACKNOWLEDGED, IN_PROGRESS, ON_HOLD, CLOSED; no separate condition |
| source_system | `source` | vendor/product/version/instance not first-class |
| resource.* | `resource` JSONB | host, instance, metric live here if callers send them |
| measurements | `metrics` JSONB object | not an array of measurements |
| short_description | `summary` | no documented 512-char cap in schema |
| original_message | `events.raw.payload` | raw is the observation store |
| error_code / platform | not indexed on events | would ride in labels/resource today |
| suppressed, maintenance | `suppressed`, `maintenance_window_id` (`0013`) | no suppress reason/expiry on the event |
| correlation_group | `correlation_group_id`; unique one group per event | OI allows many groups and typed edges |
| intelligence / remediation fields | absent | do not put on the core row yet |
| lifecycle commands | GET list/detail only | no PATCH, acknowledge, assign, clear, close |

`events.raw` already is the immutable observation. Do not add a second
authoritative raw store. A later `event_observations` table is justified only
if we need per-occurrence rows *in addition to* raw payloads (counts today
increment on the aggregate without storing each observation row).

### Knowledge vs operational definitions

| OI definition | Existing knowledge | Decision |
|---|---|---|
| operational_definitions + revisions | `knowledge.articles` + `revisions` | **do not reuse as the catalog store** |
| definition_patterns | none | new |
| definition_statistics | none | new |
| catalog_import_batches | none | new |
| error namespace/code | `knowledge.error_codes` (per published revision) | keep for articles; definitions get their own code index |
| hybrid rank 30/20/20/15/15 + exact-error boost | identification scorecard 25/15/15/10/15/10/5/5 | **different products**; do not retune article search to OI weights |

Published lab articles stay searchable. Catalog rows become unpublished
definitions (`DRAFT` / import-batch) until a reviewer publishes a definition
revision. They must not appear on `/knowledge` as certified runbooks.

### Correlation / CMDB / Incident / Remediation

| OI | Existing | Gap |
|---|---|---|
| event_relationships many-to-many | `events.group_members` unique on event_id (one group) | new edge table required in Phase 4 |
| CMDB topology | `cmdb.items` + `cmdb.relationships` + impact graph | no time-versioned topology snapshot |
| incident per group | `enrich.py` creates one incident; unique group→incident | keep; do not auto-merge incidents |
| remediation AUTO_REMEDIATION flag | automation executions mocked | flag is triage metadata only; never Execute |
| AI identification | mock `AgentOutput`; no event matcher | Phase 3 |

---

## 4. Proposed additive changes (after review, in order)

Principle: adapter + additive columns. Do not rename `summary`, `source`,
`status`, `fingerprint`, or `display_id`. Do not drop the existing unique
fingerprint index. Do not replace `events.raw`.

### Phase 1 — event adapter (smallest first PR)

Keep `POST /events` bodies working. Map optional UCEM fields into existing
JSONB (`resource`, `labels`, `metrics`) so OpenAPI can stay `0.9.0-phase9` if
the owner keeps the freeze.

Additive migration (nullable / defaulted, expand-only):

- `events.normalized.condition_fingerprint` TEXT NULL — OI identity without
  `external_id`; **not** unique in the first slice
- `events.normalized.extensions` JSONB NOT NULL DEFAULT `{}` — namespaced UCEM
  extras (error_code, platform, metric, host copies)
- `events.normalized.episode_id` UUID NULL
- Optional check: accept `unknown` severity via adapter mapping, still store
  current enum until a later additive CHECK expansion

No acknowledge/close endpoints in the first slice. No second event store.
No Execute. No OpenAPI version bump unless the owner approves additive paths.

### Phase 2 — catalog import (not published articles)

New `intelligence` or `knowledge` tables: import batches, definitions,
definition revisions, patterns, sources. CLI/API dry-run → quarantine →
idempotent re-import. Seed 1695 data rows. `AUTO_REMEDIATION` stored as
triage metadata. Searchable as unverified candidates; hidden from `/knowledge`
published list.

### Phases 3–8

Stay as the OI spec sequence: identification, graph, RCA/impact, agents,
remediation binding, hardening. Each is its own `tasks/ITSM-OI-00N.yaml` with
path-scope CI. LLM remains mock until a later, separately approved provider
task. Execute remains mocked.

---

## 5. Affected files (when implementation is approved)

No files in `itsm-master` are changed in Phase 0. Later phases, by area:

| Area | Likely paths |
|---|---|
| Events adapter | `modules/events/**`, `routers/events.py`, `migrations/versions/0032_*` |
| Contracts | `packages/api-contracts/openapi.yaml` **only if freeze is lifted** |
| Definitions | new `modules/intelligence/**` or `modules/knowledge/definitions*` |
| Catalog seed | `apps/api/src/itsm_api/intelligence_catalogs/**` (copied from this store) |
| Tests | `tests/unit/test_ucem_adapter.py`, `tests/integration/test_catalog_import.py` |
| Tasks / ADR | `tasks/ITSM-OI-00N.yaml`, `docs/adr/00NN-*.md`, `AGENTS.md` current task |
| UI | `apps/web/app/noc/**` then later admin definition manager |
| Protected | `policies/`, `services/execution-coordinator/`, `services/approvals/`, real connectors, k8s/helm/terraform — **out of scope** |

---

## 6. Dependency and migration risks

1. **OpenAPI freeze.** OI §12 adds dozens of routes. Current CI and product
   policy keep `info.version: 0.9.0-phase9`. Additive paths without a version
   bump still edit the frozen file. Need an explicit owner decision.
2. **Fingerprint semantics.** Changing the unique key would split or merge
   historical events. Phase 1 adds a parallel `condition_fingerprint` only.
3. **One group per event.** `events_gm_event_uidx` unique on event_id blocks
   OI’s “event in multiple groups”. Phase 4 must add a new membership model
   without dropping the old unique index until dual-written and backfilled.
4. **Late-update rule differs.** Today: newer `observed_at` wins; equal
   timestamps prefer `cleared` over `open`. OI: late observations cannot
   regress current condition. Changing this is a behavior change; gate it.
5. **Severity / status CHECKs.** Expanding enums is additive but clients and
   the NOC UI assume the current sets. Map UCEM enums in the adapter first.
6. **Knowledge dual-store.** Loading 1695 catalogs as published articles would
   collide with KNW lab corpora, flood `/knowledge`, and violate “unverified
   hypotheses”. Keep definitions separate.
7. **PR #72.** Middleware knowledge is still open. Do not start Application
   KB (`ITSM-KNW-010`) or an OI code PR that fights that path-scope until
   #72 lands *or* the owner sequences OI onto a different allowed_paths set.
8. **Helix / IBM i strings in catalogs.** Import as data. Do not certify.
9. **AUTO_REMEDIATION → Execute.** Forbidden. Flag is metadata.
10. **pgvector / GPU.** Existing 768-d hash embeddings. OI semantic search can
    reuse them; do not add a GPU model.

Rollback: additive columns defaulted; feature flag off = current ingest only.
No contract-phase drops without a separate approval.

---

## 7. Test baseline (existing, not re-run as a full suite in Phase 0)

Inspected in-tree tests that intelligence work must not regress:

- Events: `tests/integration/test_events.py`, `test_event_dedup.py`,
  `test_event_correlation.py`, `test_event_enrichment.py`;
  `tests/unit/test_event_fingerprint.py`, `test_event_correlation_types.py`
- Knowledge: `test_knowledge.py`, `test_knowledge_drafts.py`, per-platform
  `test_{windows,linux,kubernetes,network,database,iseries}_knowledge.py`;
  unit ranking/lifecycle/corpus/ui. Middleware tests exist on PR #72.
- AI: `test_ai_gateway.py`, `test_ai_provider.py`
- Tenant isolation: `test_tenant_isolation.py`
- Contract: `test_openapi.py` pins `0.9.0-phase9`

Phase 0 did **not** execute pytest (no product change). First implementation
PR must run the event + knowledge + openapi subset and report actual results.

OI §15.1 mandatory matrix is the acceptance backlog for Phases 1–8, not for
this audit.

---

## 8. Unresolved questions (need owner / coordinator)

**Approved 2026-12-04 (America/Phoenix): all yes** to the recommended
defaults below. ITSM-OI-001 implements the adapter slice.

1. **May Phase 1 edit OpenAPI while keeping `0.9.0-phase9`, or must the
   adapter use only existing `EventCreate` JSONB fields?** Recommended default:
   JSONB adapter, no OpenAPI edit, no new routes.
2. **Confirm catalogs import as unpublished operational definitions, not as
   `/knowledge` articles.** Recommended: yes.
3. **First code slice after approval: OI Phase 1 (event adapter) or Phase 2
   (catalog import)?** Spec says in order: Phase 1 then 2. Recommended: follow
   that order unless the owner wants searchable definitions first.
4. **Fingerprint: keep current unique key forever, or plan a later dual-write
   to condition fingerprint uniqueness?** Recommended: keep forever for
   delivery/condition-as-today; condition_fingerprint is extra.
5. **Lifecycle: add ACKNOWLEDGE/CLOSE in a later events slice, or never (NOC
   stays open/cleared)?**
6. **Application KB (`ITSM-KNW-010`) vs OI catalogs.** Application systems
   were next on the knowledge tour after middleware. OI `cicd`/`cloud`/
   `container` catalogs are not that tour. Wait for #72 before KNW-010;
   OI Phase 2 is a different store.
7. **Scoring weights.** Knowledge hybrid weights stay for article search. OI
   identification weights are a new profile. Do not average scorecards.
8. **LLM.** Stay on the mock provider through identification Phase 3 unless a
   separate live-provider milestone is approved.
9. **Where to land Phase 0 docs in git.** This package lives in the project
   store for review. Copy into `itsm-master/docs/intelligence/` only after
   approval, as `ITSM-OI-000`, still no behavior change.

---

## 9. Phased implementation plan (ITSM tasks)

Align OI phases to one path-scoped task each. Do not start until this document
is reviewed.

| OI phase | Proposed task | Objective | Depends on |
|---|---|---|---|
| 0 | *(this audit)* | Mapping + plan; store docs only | — |
| 0b | `ITSM-OI-000` | Copy reviewed docs + ADR into the repo; no behavior | owner review |
| 1 | `ITSM-OI-001` | UCEM adapter + additive columns; ingest regression | OI-000, events 0011–0014 |
| 2 | `ITSM-OI-002` | Import 16 catalogs into staging definitions | OI-001 |
| 3 | `ITSM-OI-003` | Identification engine + scorecards; mock LLM | OI-002, AI-001 |
| 4 | `ITSM-OI-004` | Event-to-event graph + relationship UI | OI-003 |
| 5 | `ITSM-OI-005` | RCA, impact, ITSM link table | OI-004, CMDB, incidents |
| 6 | `ITSM-OI-006` | Scheduled agents, proposals, replay | OI-005 |
| 7 | `ITSM-OI-007` | Bind AUTO_REMEDIATION to mocked remediation only | OI-006, approvals |
| 8 | `ITSM-OI-008` | Load/security/docs; still no live execute | OI-007 |

Each task lists intended files, acceptance tests, and rollback *before* coding.
Gates from OI §15 apply. Human-gated remediation, tenant isolation, typed
event relationships, independent scorecards, and source provenance are
foundational — they are not optional later add-ons, but they are **not** in
the first code PR.

### Recommended first code PR (after approval)

`ITSM-OI-001` only:

- Adapter maps UCEM-ish optional keys into `resource` / `labels` / `metrics`
- Additive nullable `condition_fingerprint`, `extensions`, `episode_id`
- Tests: existing ingest still works; tenant still from token; duplicate
  delivery still 200/idempotent; extra fields persist in extensions
- No new public routes, no catalog import, no Execute, no OpenAPI bump
  (unless question 1 is answered otherwise)

---

## 10. Constraints carried forward

- OpenAPI stays `0.9.0-phase9` until the owner says otherwise
- No Execute control, no live or unmanaged-target execute, no GPU
- No Grafana/Helix/The Candidate as product UI
- Do not claim ITIL, IBM i, vendor, or model correctness
- Spec has no Phase 10
- Do not merge PRs; do not start Application KB until middleware #72 lands
- Catalog `AUTO_REMEDIATION` is never authorization
