# ADR-0056 — Lab tenant reports first slice

- **Status:** Accepted (Product UI, ITSM-RPT-001, 2026-12-05 America/Phoenix)
- **Context:** Phase 7 shipped compute-on-read `GET /dashboards/executive`
  (ADR-0016) with no product UI. The application shell left Reporting as
  an honest stub at `/reporting` (ADR-0028). Owner approved the first lab
  `/reports` slice on 2026-12-05 (America/Phoenix): a small set of
  read-only metric cards and one trend from metrics already stored
  (incidents, SLA timers, events, Operational Intelligence), seeded from
  Tenant Alpha, with distinctive ITSM Master ink-navy chrome. Not Grafana
  as product UI. No graph vendor. OpenAPI stays `0.9.0-phase9`. Execute
  stays mocked. There is no Phase 10.
- **Decision:**
  - Add FORCE RLS table `reporting.lab_daily_metrics`. Tenant comes from
    the JWT GUC only. Query and body `tenant_id` are ignored. `itsm_app`
    has SELECT/INSERT/UPDATE/DELETE; TRUNCATE stays revoked.
  - Lab HTTP `GET /reports` (and dual `/api/v1/reports`) is **not** added
    to the frozen OpenAPI file. Additive include
    `GET /dashboards/executive?include=reports` carries the same payload
    on the existing executive route.
  - Cards are compute-on-read from stored tenant rows, then materialized
    for today: open incidents, SLA timers, SLA breaches, open events, and
    OI assessments. One trend is open events by UTC day for seven days,
    including zeros for days with no stored events. Alpha seed writes
    those aggregates from existing demo/OI rows. Beta gets its own zeros
    or own counts, never Alpha’s.
  - Product UI `/reports` replaces the Reporting stub. `/reporting`
    redirects to `/reports`. Chrome is ink-navy card headers and CSS bars
    plus a table. No chart library, no Grafana embed, no `obs` profile.
  - Execute stays mocked and lab-only. This UI does not call
    `POST /executions`. Identification scores are not authorization.
- **Consequences:** Reporting is a working lab destination, not a stub.
  Problems and changes stay stubs. Knowledge, `knowledge_corpus`,
  execution-coordinator, real connectors, and k8s/helm/terraform stay
  out of this slice. IBM i is not certified. Not Phase 10. Production
  activation needs a separate security-reviewed milestone.
