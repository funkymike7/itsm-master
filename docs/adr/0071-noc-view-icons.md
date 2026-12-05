# ADR-0071 — Icon buttons for NOC views

- **Status:** Accepted (Product UI, ITSM-UI-017, 2026-12-05 America/Phoenix)
- **Context:** The NOC offered thirteen named view buttons: Event stream,
  Groups, Maintenance, Topology, Relationships, Root Cause, Impact, ITSM
  Records, Agents, Proposals, Replay, Remediation, and Event test. The
  names wrapped onto a second row. The frozen OpenAPI file stays
  `0.9.0-phase9`.
- **Decision:** Each view is its own icon button. Hover shows the current
  name, and that same name is the accessible name. The selected view stays
  filled. The lab web stays on port 3100.
- **Consequences:** The view row is one short line of icons. The name is
  on hover. This is not Phase 10. IBM i is not certified. Not Grafana.
  Execution stays mocked.
