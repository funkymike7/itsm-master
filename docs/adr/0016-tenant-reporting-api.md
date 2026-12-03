# ADR-0016 — Tenant-scoped reporting API

- **Status:** Accepted (Phase 7, ITSM-DSH-001)
- **Context:** Spec §12/§13 executive workspace needs tenant metrics.
  Grafana/Loki profile `obs` stays off (D18/D26/D37/D55/D62). Reporting
  schema USAGE was revoked from `itsm_app` until this task (D68).
- **Decision:** `GRANT USAGE ON SCHEMA reporting TO itsm_app`. Executive
  metrics are **compute-on-read** from existing tenant tables (incidents,
  SLA timers/breaches, major overlay, changes, requests, assets,
  releases). Missing domains yield `0`. Optional
  `reporting.dashboard_snapshots` materializes the same view. FORCE RLS
  on new tables. `GET /dashboards/executive` always returns **this**
  tenant’s numbers (zeros for beta, never alpha’s counts). Snapshot
  writes fail closed on audit (`503`). Denominators are documented in
  OpenAPI. Tenant from JWT. Body `tenant_id` ignored.
- **Consequences:** No Grafana embed. No `apps/web`. No high-cardinality
  per-CI series. Improvement stays out of this change. `POST /executions`
  is unchanged.
