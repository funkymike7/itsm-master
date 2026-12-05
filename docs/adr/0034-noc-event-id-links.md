# ADR-0034 — NOC event ID links

- **Status:** Accepted (Product UI, ITSM-UI-005, 2026-12-04 America/Phoenix)
- **Context:** Stream rows showed EVT- as plain text. The owner asked
  whether events should be clickable. ADR-0027 already sends linked
  incidents to Desk. This is not Grafana.
- **Decision:**
  - The **EVT- id is a visible link**. The rest of the washed row is not
    a click target.
  - Href order: Desk when the correlated group has `incident_id`; else
    the group; else a thin `GET /events/{id}` read on `/noc?view=stream&event=`.
  - That read is not a second incident screen (no queue, SLA, activity,
    or Execute).
  - Status and severity stay words. OpenAPI stays `0.9.0-phase9`.
- **Consequences:** Stream IDs drill into records the API already has.
  Not Phase 10. Not Grafana.
