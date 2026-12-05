# ADR-0050 — Operational Intelligence event graph

- **Status:** Accepted (Product UI, ITSM-OI-004, 2026-12-04 America/Phoenix)
- **Context:** Events already persist UCEM extras (ADR-0045 / OI-001) and
  identification assessments (ADR-0049 / OI-003). Correlation groups from
  ITSM-EVT-002 still enforce one group per event via
  `events_gm_event_uidx`. Spec §6 requires first-class many-to-many typed
  event-to-event edges, derived inverse labels, and multi-group membership
  without using a stored parent ID as authority. OpenAPI stays
  `0.9.0-phase9`. Azure knowledge (ADR-0048) is already on main. AWS KB
  is ADR-0051 and a separate program.
- **Decision:**
  - Add `events.relationships` and append-only `events.relationship_revisions`
    (FORCE RLS). Composite FKs to `events.normalized (tenant_id, id)` prevent
    cross-tenant edges. CHECK rejects self-edges. Symmetric types store
    `source_event_id < target_event_id`. A partial unique index rejects
    duplicate live edges (`PROPOSED`, `ACTIVE`, `VALIDATED`).
  - Canonical types and inverse labels follow spec §6. Inverse labels are
    computed at read time; they are not stored as a second edge.
  - Cycle detection runs for causal and hierarchy types before insert, under
    a tenant advisory lock. General correlation types may contain cycles.
  - Traversal is bounded (depth 4, 200 nodes) with a visited set.
  - Add `events.graph_groups` / `events.graph_group_members` so an event may
    belong to multiple groups. Do not drop `events_gm_event_uidx`.
  - Carry the neighborhood on existing `GET /events/{id}?include=graph`.
    Do not bump OpenAPI. Do not add a graph vendor or Grafana product UI.
  - Identification scorecards are independent; they are not averaged into
    graph permission. Creating an edge does not require an assessment.
- **Consequences:** NOC can show a relationship map with a nested list
  fallback. RCA, impact assessments, ITSM record links, scheduled agents,
  and remediation binding stay later phases. Published knowledge and
  Azure/AWS KB stay out of this slice. Not Phase 10.
