# ADR-0070 — Icon buttons for event and incident actions

- **Status:** Accepted (Product UI, ITSM-UI-016, 2026-12-05 America/Phoenix)
- **Context:** The event stream and the incident queue offered selection
  actions in a named dropdown plus an Apply button. That row used more
  width than the four actions need. An operator could open the menu with
  nothing selected. The frozen OpenAPI file stays `0.9.0-phase9`.
- **Decision:** Each action is an icon button. The accessible name and
  the tooltip keep the action words. Event actions are take ownership,
  close, acknowledge, and suppress. Incident actions are take ownership,
  resolve, and cancel. Every action button stays disabled until at least
  one row on the page is selected. Resolve and cancel still require a
  reason: the first press opens the reason field, and the same button
  runs the action after the reason is filled. The lab web stays on port
  3100.
- **Consequences:** The action row is shorter. A press with no selection
  does nothing. This is not Phase 10. IBM i is not certified. Not Grafana.
  Execution stays mocked.
