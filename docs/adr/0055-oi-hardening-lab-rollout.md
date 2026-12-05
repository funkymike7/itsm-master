# ADR-0055 — Operational Intelligence hardening and lab rollout

- **Status:** Accepted (Product UI, ITSM-OI-008, 2026-12-05 America/Phoenix)
- **Context:** Events already persist UCEM extras (ADR-0045), unpublished
  definitions (ADR-0047), identification assessments (ADR-0049), typed
  edges (ADR-0050), RCA/impact plus ITSM links (ADR-0052), scheduled
  agents (ADR-0053), and mocked remediation binding (ADR-0054). Spec §15
  phase 8 requires load/failure tests, a rollback drill, documentation,
  and sign-off. Spec §15.1 requires cross-tenant search, vector, graph,
  cache, export, and worker isolation; a permission matrix; redaction;
  audit immutability during retention; outbox retry and loop prevention;
  backup restore and feature-flag rollback. OpenAPI stays `0.9.0-phase9`.
  Lab load targets in spec §14 are provisional. Execute stays mocked.
  No live LLM. No GPU. There is no Phase 10.
- **Decision:**
  - Add lab flag `ITSM_OI_ENABLED` (default on when unset). `0` / `false`
    / `off` stops new OI writes (identify, agent tick/execute, remediation
    evaluate/execute, lab collection POSTs) and returns `503 oi_disabled`
    on those HTTP routes. Event ingest and stored observations remain.
    Existing assessments are not deleted. This is the rollback drill;
    it is not production deprovisioning.
  - Lab HTTP stays off the frozen OpenAPI file. Additive collection paths
    `GET /intelligence/definitions` (lexical search) and
    `GET /intelligence/export` (tenant-scoped, redacted) are gated by the
    flag and the permission matrix. `GET /events/{id}?include=intelligence`
    carries stored assessments on the existing event route.
  - Roles from spec §14. `integration_writer` may ingest events and cannot
    read OI collections. Mocked execute HTTP requires `remediation_approver`
    or `tenant_admin`. High confidence is still not authorization. Live
    execute stays disabled.
  - Redact credentials and tokens (reuse `itsm_api.modules.ai.types.redact`)
    before identification scoring and mock-LLM prompts. Cache keys for OI
    use the existing `tenant:{tenant_id}:` prefix (Valkey is not deployed).
  - Hash-to-vector semantic scoring stays in-process (768-d) over
    same-tenant unpublished definitions only. Knowledge `/knowledge` search
    stays a different product; OI catalogs are not published articles.
  - Outbox remains at-least-once with unique `(tenant_id, event_id)`. OI
    notification helpers refuse to enqueue a type that would loop on the
    consumed event. Unpublished rows may be drained again until marked
    published; retry is capped at 8 attempts in the helper.
  - `audit.events` stays append-only (ADR-0003). `intelligence.assessments`
    stay `SELECT, INSERT` only. Restore uses the existing `pg_dump` /
    `itsm_restore` drill (ADR-0020); `intelligence.*` and
    `events.relationships` ride in the same dump. SeaweedFS is not drilled.
  - Lab load stays a documented local procedure. CI does not run a
    15-minute soak or a 500/sec burst. No GPU. No Grafana product UI.
- **Consequences:** Phase 8 of Operational Intelligence can be signed off
  as lab-ready with isolation and rollback evidence. Production activation
  remains a separate security-reviewed milestone. Published knowledge and
  `/knowledge` stay out of this slice. IBM i is not certified. Not Phase 10.
