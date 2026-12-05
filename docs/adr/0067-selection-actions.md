# ADR-0067 — Checkboxes and actions on events and incidents

- **Status:** Accepted (Product UI, ITSM-UI-013, 2026-12-05 America/Phoenix)
- **Context:** The event stream and the incident queue listed records one at a
  time. An operator could not select several and run one action. Incident
  close and assignment already exist on the incident API. Event close,
  ownership, acknowledge, and suppress did not. The frozen OpenAPI file stays
  `0.9.0-phase9`.
- **Decision:** Each open event row and each incident row has a checkbox.
  The operator picks one or more on the loaded page, chooses an action, and
  applies it. Incident actions are take ownership, close, and cancel. Close
  uses the existing transition and is allowed from resolved. Take ownership
  sets the assignee to the signed-in email, or the subject when email is
  absent. Cancel needs a reason. Event actions are take ownership, close,
  acknowledge, and suppress. Close sets status to cleared, so the event
  leaves the open stream. Ownership and acknowledgement are stored on the
  event operator record. A later ingest cannot replace that record. The
  actor is the token subject. The body cannot set tenant, owner, or
  assignee. The event route is `POST /events/{id}/actions` and
  `POST /api/v1/events/{id}/actions`. It is a lab route and is not added to
  the frozen OpenAPI file. The lab web stays on port 3100.
- **Consequences:** Selected rows share one action. A row the state machine
  rejects stays unchanged and the page says why. This is not Phase 10. IBM i
  is not certified. Not Grafana. Execution stays mocked.
