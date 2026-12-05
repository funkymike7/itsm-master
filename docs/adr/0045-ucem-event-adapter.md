# ADR-0045 — UCEM event ingest adapter

- **Status:** Accepted (Product UI, ITSM-OI-001, 2026-12-04 America/Phoenix)
- **Context:** The owner approved the Operational Intelligence Phase 0 plan
  (store `docs/intelligence/current-state.md`). The product already has
  immutable `events.raw`, `events.normalized`, fingerprint dedup, and
  correlation groups. The OI spec proposes a broader Universal Common
  Event Model. OpenAPI stays `0.9.0-phase9`. Catalogs are unverified
  hypotheses and are not this slice. Execute stays mocked.
- **Decision:**
  - Keep the unique key `(tenant_id, source, fingerprint)` where fingerprint
    still hashes `source`, `external_id`, `event_class`, and `resource`.
  - Add nullable `condition_fingerprint` (no unique constraint), nullable
    `episode_id`, and `extensions` JSONB. Map UCEM aliases
    (`external_event_id`, `short_description`, `event_timestamp`, uppercase
    severity, `UNKNOWN`/`OK` → `info`) onto existing EventCreate fields.
  - Copy host/instance/error_code/metric into **labels/metrics**, not
    `resource`, so extras cannot split today's fingerprint.
  - No new HTTP routes, no OpenAPI edit, no catalog import, no
    acknowledge/close, no Execute control, no live LLM, no GPU.
- **Consequences:** Existing `POST /events` bodies keep working. UCEM-shaped
  lab payloads persist extras for later identification. Published
  `/knowledge` articles stay a separate store. IBM i strings in catalogs
  remain uncertified. Not Phase 10.
