# ADR-0004 — Shared-database commercial multi-tenancy with RLS

- **Status:** Accepted (D2, 2026-12-02 America/Phoenix)
- **Context:** Spec §12: every tenant-owned row has `tenant_id`; RLS with a non-bypass application role.
- **Decision:** One PostgreSQL cluster, one database `itsm`. Application connects as `itsm_app` (`NOBYPASSRLS`). Migrations and seed run as `itsm_migrator` (`BYPASSRLS`). Session GUC `app.tenant_id` is set from verified context, never from the body. Tenant-owned tables use `ENABLE` + `FORCE` row level security. `TRUNCATE` is revoked from `itsm_app` because it is not subject to RLS.
- **Consequences:** Cross-tenant denial is a FOUND-001 acceptance test. Database-per-tenant remains a later extraction if a customer requires it.
