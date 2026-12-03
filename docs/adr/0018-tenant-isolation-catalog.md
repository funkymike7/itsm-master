# ADR-0018 — Tenant isolation catalog

- **Status:** Accepted (Phase 8 start, ITSM-ISO-001, 2026-12-03 America/Phoenix)
- **Context:** Spec §14/§16 require tenant isolation including embeddings,
  cache, queues, object storage, runners, and model requests. FOUND-001
  proved FORCE RLS on `tenant.tenants`, `tenant.settings`, and
  `identity.users`. Domain HTTP tests return 404 across tenants. There was
  no catalog that every table with `tenant_id` is ENABLE + FORCE RLS.
  Valkey is not in default Compose. SeaweedFS stays on profile `objects`
  (off). Grafana/Loki/Prometheus processes stay on profile `obs` (off).
- **Decision:** A read-only `pg_class` catalog asserts ENABLE + FORCE RLS
  on every base table with a `tenant_id` column, including
  `knowledge.embeddings`, `ai.invocations`, `automation.executions`,
  `approval.decisions`, `reporting.*`, `integration.outbox` / `inbox`, and
  `audit.events`. `itsm_app` remains `NOBYPASSRLS`. Empty GUC yields no
  tenant rows. Do not DISABLE RLS on the full catalog in CI (lock risk);
  the three-table red/green proof in FOUND-001 stays. No public
  `GET /tenancy/isolation-report` (D83).
- **Inventory (not new services):**
  - **Cache:** Valkey is not deployed. When added, keys MUST be
    `tenant:{tenant_id}:…` (`itsm_api.tenancy.cache_key`).
  - **Queues:** RabbitMQ is on the default profile. Outbox envelope
    `tenant_id` is taken from the row, not the request body. Routing key
    is `itsm.{tenant_id}.{event_type}`. Domain writers on `itsm_app` MUST
    `set_tenant_guc` before write. The platform publisher drains as
    `itsm_migrator` (`BYPASSRLS`) so it can publish every tenant’s
    unpublished rows; it still labels the routing key with that row’s
    `tenant_id`.
  - **Object storage:** SeaweedFS profile `objects` stays off. Attachments
    do not exist. Prefix reserved by ADR-0006: `tenant/{tenant_id}/…`.
  - **Runners / model requests:** Execute stays ADR-0009 lab mock R0/R1.
    `automation.executions` and `ai.invocations` are in the FORCE RLS
    catalog. Cross-tenant embedding search hides beta.
- **Consequences:** Phase 8 security, restore, load, a11y, and AI eval
  stay out of this change. Live execute, Grafana/`obs`, Valkey, and
  SeaweedFS are not enabled. `POST /executions` is unchanged. OpenAPI
  `0.8.0-phase8`.
