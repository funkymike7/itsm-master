# ADR-0012 — Major-incident coordination overlay

- **Status:** Accepted (Phase 7, ITSM-MAJ-001)
- **Context:** Spec §13 and the Phase 7 plan require a major-incident
  practice (commander, cadence, timeline, communications, PIR) without
  inventing a parallel ticket type. Existing incidents already carry
  impact/urgency priority (ADR matrix) and a validated state machine.
  Execute stays ADR-0008/0009 lab mock R0/R1; G8 approval is not waived
  by coordination status. No SMTP, SMS, Slack, or webhook delivery is
  in scope for this phase (D61).
- **Decision:** Major incident is a **1:1 overlay** on
  `incident.major_incidents` keyed by `(tenant_id, incident_id)`. Declare
  stores commander and communications cadence, sets overlay status
  `active`, and appends a `declared` timeline row. It does **not** change
  `incident.incidents.state` or `priority`, does **not** auto-P1 (D60),
  and does **not** authorize `POST /executions`. Communications rows are
  records only (`delivered` is always false). PIR rows are human-authored
  (`PIR-#######`); creating a PIR does not close the incident. Cadence
  allowlist: `15m` / `30m` / `1h` / `2h` / `4h`. Tenant comes from the
  access token; body `tenant_id` is ignored. Writes are audited and
  outboxed (`incident.major_declared`, `incident.major_stand_down`,
  `incident.communication_recorded`, `incident.pir_recorded`). Overlay
  tables ENABLE + FORCE RLS. Audit failure returns `503 audit_unavailable`
  and rolls back.
- **Consequences:** Non-major incidents keep the existing schema. There is
  no notification gateway. Later Phase 7 modules (assets, release, forms,
  dashboards, improvement) stay out of this change. Live and
  unmanaged-target execute stay disabled.
