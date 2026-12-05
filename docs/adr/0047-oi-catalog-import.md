# ADR-0047 — Operational Intelligence catalog import

- **Status:** Accepted (Product UI, ITSM-OI-002, 2026-12-04 America/Phoenix)
- **Context:** The owner approved the Operational Intelligence Phase 0 plan
  (`docs/intelligence/current-state.md`). Phase 1 (ITSM-OI-001) mapped UCEM
  aliases onto existing `POST /events` without changing the unique
  `(tenant_id, source, fingerprint)` key and without replacing `events.raw`.
  The 16 pipe-delimited catalogs are unverified identification hypotheses,
  not published `/knowledge` articles and not Application KB. OpenAPI stays
  `0.9.0-phase9`. Execute stays mocked.
- **Decision:**
  - Store catalogs in a new `intelligence` schema: import batches,
    quarantine rows, definitions, and definition revisions. Do not write
    them through `knowledge.articles` / `knowledge.revisions`.
  - Seed Alpha only as `lifecycle=draft`. They must not appear on
    `/knowledge`. Do not edit `knowledge_corpus` or the knowledge UI.
  - `PLATFORM` is a product/component label (for example `Linux errno` or
    `Apache Kafka / Confluent`). Family comes from the catalog filename,
    not from the knowledge UI enum
    (`windows|linux|kubernetes|network|database|iseries|middleware`).
  - Skip the in-band `PLATFORM|ERROR_CODE|…` header. Identity is uuid5 of
    tenant + source file + row hash. Re-import is idempotent.
  - `AUTO_REMEDIATION` (`NO` / `REVIEW` / `CONDITIONAL`) is triage
    metadata only. It is never authorization and never Execute.
  - IBM i values in `unix_list.txt` are uncertified labels. Source-product
    strings in `monitoring_list.txt` are catalog data, not product branding.
  - No new HTTP routes. No OpenAPI edit. No GPU. No live LLM. No Grafana
    product UI. Identification, RCA, Azure/AWS KB, and Application KB
    stay out of this slice.
- **Consequences:** Lab seed loads 1695 unpublished definitions for later
  identification. Published knowledge articles stay a separate store.
  Event ingest is unchanged. Not Phase 10.
