# UCEM → ITSM Master field mapping

Date: 2026-12-04 (America/Phoenix)
Companion to `docs/intelligence/current-state.md`. Existing names stay public.
Adapter maps inbound UCEM into these columns; do not silently rename.

Severity/status in the product are lowercase. OI spec uses uppercase enums.
Adapter lowercases on write and uppercases only if a future read-model needs it.

## Identity and time

| UCEM field | Existing | Strategy |
|---|---|---|
| event_id | `events.normalized.id` | reuse |
| event_number | `display_id` | reuse |
| tenant_id | JWT / webhook tenant | never from body |
| integration_id | none | Phase 1: `labels.integration_id` or extensions |
| external_event_id | `external_id` | reuse |
| event_class | `event_class` TEXT | reuse; enum validation later |
| event_type | none | extensions |
| event_name | none | extensions or summary |
| schema_version | none | extensions |
| event_revision | `record_version` | optimistic concurrency; not UCEM revision |
| fingerprint (delivery/current) | SHA-256(source, external_id, event_class, resource) | **keep unique index** |
| fingerprint (OI condition) | none | new `condition_fingerprint` nullable |
| episode_id | none | new nullable UUID |
| event_timestamp | `observed_at` | reuse |
| received_timestamp | `received_at` | reuse |
| first_occurrence | `created_at` of aggregate (approx) | document; do not rename |
| last_occurrence | `last_seen` | reuse |
| created/modified | `created_at` / `updated_at` | reuse |
| acknowledged/assigned/cleared/closed/reopened/expiration | none | Phase 1b lifecycle; not first slice |
| source_timezone, timestamp_inferred | none | extensions |

## Lifecycle

| UCEM | Existing | Strategy |
|---|---|---|
| status OPEN | `status=open` | map |
| status CLEARED | `status=cleared` | map |
| ACKNOWLEDGED, IN_PROGRESS, ON_HOLD, CLOSED | none | later additive enum + commands |
| condition_state ACTIVE/NORMAL/UNKNOWN/NOT_APPLICABLE | none | extensions until CHECK expansion |
| severity CRITICAL/MAJOR/MINOR/WARNING/INFO | matching lowercase | map |
| UNKNOWN, OK | none | map UNKNOWN→info or refuse; decide in OI-001 |
| source_severity, original_severity, highest_severity | none | extensions |
| priority, impact, urgency | incident module owns these | do not copy onto event as authority |
| suppressed | `suppressed` bool | reuse |
| maintenance_mode | `maintenance_window_id` not null | reuse |
| actionable | none | extensions |
| occurrence_count | `occurrence_count` | reuse |
| reopen_count, status_reason | none | later |

## Source, resource, measurements, description

| UCEM | Existing | Strategy |
|---|---|---|
| source_system | `source` | reuse |
| source_vendor/product/version/instance/host/class/rule | none | `labels.*` or extensions |
| raw_payload_id | `raw_id` → `events.raw` | reuse; raw is immutable |
| host, host_fqdn, ip, instance, platform, ci_id, service_id | `resource` JSONB (`identity`, `service_id` already read by enrich) | document canonical keys in adapter |
| metric_* | `metrics` JSONB | single object today; array later in event_measurements |
| short_description | `summary` | reuse |
| long_description, original_message, normalized_message | raw payload / none | original stays in raw; do not truncate silently |
| error_code, error_namespace, error_provider, platform | none on event | extensions + later index |
| probable_cause, recommended_action | none on event | filled by identification; not ingest |

## Classification, ownership, correlation, impact, intelligence, remediation

Store in `extensions` or later satellite tables. Do not add 80 columns to
`events.normalized` in Phase 1.

| Group | Existing hook | Phase |
|---|---|---|
| tags, category | `labels` JSONB | 1 adapter |
| assigned_user/group | none on event | later; incident has assignee |
| correlation_group | `correlation_group_id` plus `events.graph_groups` | keep legacy 1:1; many-to-many membership in Phase 4 |
| parent/root event ids | none | derived from graph, not stored as authority |
| trace_id, span_id | none | labels |
| business impact fields | CMDB health + incident priority | Phase 5 |
| intelligence_* | none | Phase 3 `intelligence.assessments` |
| remediation_* | automation executions | Phase 7; catalog flag is metadata only |

## Catalog row → definition (Phase 2)

| Catalog column | Definition field | Notes |
|---|---|---|
| PLATFORM | product / component label + family map | not `knowledge.revisions.platform` enum |
| ERROR_CODE | error_code; `MESSAGE` = no stable code | scope by platform family |
| MESSAGE_PATTERN | pattern text; not assumed regex | store as literal until approved |
| CATEGORY | category | as-is |
| DEFAULT_SEVERITY | suggested severity | lowercase for product enums |
| PROBABLE_CAUSE | diagnostic hypothesis | unverified |
| RECOMMENDED_ACTION | recommended diagnostic/action text | not an executable runbook |
| AUTO_REMEDIATION | triage enum NO/REVIEW/CONDITIONAL | never Execute |

Skip the in-band header row `PLATFORM|ERROR_CODE|...`. Stable definition id:
uuid5 of tenant + source file + row hash (ITSM-OI-002). Wording changes
create a new row hash and a new draft definition in this slice.

## Knowledge article search (unchanged)

| Article rank factor | Weight | OI identification factor | Weight |
|---|---:|---|---:|
| semantic | 0.30 | scoped error code | 25 |
| keywords | 0.20 | platform/version | 15 |
| environment | 0.20 | keywords | 15 |
| historical | 0.15 | message pattern | 10 |
| freshness | 0.15 | semantic | 15 |
| exact error (additive) | 1.0 | LLM | 10 |
| | | historical | 5 |
| | | environmental | 5 |

Do not retune article search to identification weights. Do not average the
six OI scorecards into a permission.

## Identification assessments (Phase 3 / ITSM-OI-003)

| OI field | Store | Notes |
|---|---|---|
| analysis_id | `intelligence.assessments.id` | append-only; reanalysis inserts |
| intelligence_status | `decision` | IDENTIFIED / AMBIGUOUS / UNKNOWN / PENDING / FAILED |
| matched_definition_id / version | `matched_definition_id`, `matched_revision_id` | unpublished definitions only |
| identification_confidence | `identification_score` | spec 5.1, normalized by available weight |
| factor scores | `factor_scores` JSONB | 0–100 or omitted when unavailable |
| evidence coverage / margin | `evidence_coverage`, `confidence_margin` | gates 60% / 10 points |
| llm_score | `llm_score` | null on abstain / outage / invalid mock output |
| six scorecards | `scorecards` JSONB | identification computed; others `not_computed` |
| AUTO_REMEDIATION | `auto_remediation` | metadata copy; never Execute |
