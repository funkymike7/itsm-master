# ADR-0052 — Operational Intelligence RCA, impact, and ITSM links

- **Status:** Accepted (Product UI, ITSM-OI-005, 2026-12-05 America/Phoenix)
- **Context:** Events already persist UCEM extras (ADR-0045), unpublished
  definitions (ADR-0047), identification assessments (ADR-0049), and
  many-to-many typed edges (ADR-0050). Spec §7 requires stored root-cause
  and service-impact assessments that use graph direction, diagnostics,
  CMDB topology, redundancy, and temporal order. Spec §8 requires a
  separate event-to-record link table. Problem Management owns confirmed
  root cause. Identification scorecards stay independent and are not RCA
  authority. OpenAPI stays `0.9.0-phase9`. AWS knowledge (ADR-0051) is a
  separate program. Event graph (ADR-0050) is already on main.
- **Decision:**
  - Add append-only `intelligence.root_cause_assessments` and
    `intelligence.impact_assessments` (FORCE RLS). Composite FKs to
    `events.normalized (tenant_id, id)` prevent cross-tenant rows.
  - Snapshot the CMDB neighborhood used for an assessment into
    `intelligence.topology_snapshots`. Impact uses the snapshot, not a
    live walk that can drift after the fact.
  - RCA ranks multiple candidates with spec §5.2 weights (diagnostic 35,
    topology 20, temporal 15, verified causal pattern 15, counterevidence
    15). Alternative roots stay visible. Status is hypothesis/candidate
    until Problem Management confirms. Assessments never set
    `confirmed=true` automatically.
  - Impact does not treat a single failed member of a redundant set as a
    service outage. Affected user counts stay null unless authorized
    evidence is present. Impact confidence is not magnitude of impact.
  - Add `events.record_links` for INCIDENT, PROBLEM, CHANGE, and the
    other spec §8 related types. Ticket status is never copied onto the
    event. Closing an incident does not clear an active event. Parent
    event recovery does not clear children.
  - Keep one incident per eligible correlation group. Splitting a group
    moves membership and does not delete the original incident.
  - Carry assessments on existing `GET /events/{id}?include=rca,impact,itsm`.
    Do not bump OpenAPI. Do not add RCA HTTP routes.
  - Identification assessments are not read when ranking RCA. Creating
    an RCA row does not require an identification score.
- **Consequences:** NOC can show Root Cause, Impact, and ITSM Records on
  the existing desk/NOC surface with a nested list fallback. Scheduled
  agents, remediation binding, and live LLM stay later phases. Published
  knowledge and Azure/AWS KB stay out of this slice. Not Phase 10.
