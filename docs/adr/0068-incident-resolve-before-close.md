# ADR-0068 — Resolve an incident with a reason before close

- **Status:** Accepted (Product UI, ITSM-UI-014, 2026-12-05 America/Phoenix)
- **Context:** The incident queue offered Close on the selection bar. Close
  is allowed only from resolved. An operator has to record a resolution
  reason before the incident can be closed. The frozen OpenAPI file stays
  `0.9.0-phase9`.
- **Decision:** The incident selection actions are take ownership, resolve,
  and cancel. Resolve requires a reason and transitions to resolved from
  resolution in progress. The reason is stored as the resolution. The
  incident state machine rejects resolved when the reason is missing or
  blank. Close stays on the incident page and is still allowed only from
  resolved. Event close is unchanged. The lab web stays on port 3100.
- **Consequences:** A selected incident that is not in resolution in
  progress stays unchanged and the page says why. This is not Phase 10.
  IBM i is not certified. Not Grafana. Execution stays mocked.
