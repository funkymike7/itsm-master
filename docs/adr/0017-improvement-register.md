# ADR-0017 — Continual-improvement register

- **Status:** Accepted (Phase 7 exit, ITSM-IMP-001)
- **Context:** Spec §2/§16 continual improvement. Benefits are recorded
  numbers with unit text. Spec §18 illustrative \$/hour ROI figures are
  **not** acceptance criteria. Human-authored records (D67). Reuse
  `reporting` schema (D59). Not a certified ITIL CSI implementation.
- **Decision:** `reporting.improvements` with FORCE RLS. States
  `identified` / `assessing` / `in_progress` / `verified` / `closed` /
  `cancelled`. Optional links to incident, PIR, problem, change, and
  release: unknown id is `400`; other-tenant id is `404`. Tenant from
  JWT. Body `tenant_id` ignored. Outbox `improvement.opened` and
  `improvement.verified`. Audit fail-closed (`503`). Executive dashboard
  adds `improvement_open_count` (identified/assessing/in_progress).
- **Consequences:** Phase 7 APIs (major, assets, releases, forms,
  dashboards, improvement) exist as tenant-isolated contracts. Live
  execute, Grafana, SMTP/SMS, and `apps/web` stay out of this phase.
  `POST /executions` is unchanged.
