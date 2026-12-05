# ADR-0053 — Operational Intelligence scheduled agents and proposals

- **Status:** Accepted (Product UI, ITSM-OI-006, 2026-12-05 America/Phoenix)
- **Context:** Events already persist UCEM extras (ADR-0045), unpublished
  definitions (ADR-0047), identification assessments (ADR-0049), typed
  edges (ADR-0050), and stored RCA/impact plus ITSM links (ADR-0052).
  Spec §9 requires scheduled knowledge-discovery jobs, a source
  registry, human-reviewed proposals with provenance, and historical
  replay/calibration. Spec §15 phase 6 forbids autonomous publication.
  OpenAPI stays `0.9.0-phase9`. Execute stays mocked. No live LLM.
- **Decision:**
  - Add FORCE RLS tables `intelligence.knowledge_sources`,
    `intelligence.agent_schedules`, `intelligence.agent_runs`,
    `intelligence.knowledge_proposals`, `intelligence.feedback_labels`,
    `intelligence.replay_runs`, and `intelligence.calibration_reports`.
    Tenant comes from the JWT GUC only. Composite FKs keep rows inside
    one tenant.
  - Scheduler supports UTC cron, enable/disable, manual run, concurrency
    lease, heartbeat, timeout, cancellation, exponential backoff with
    jitter, dead-letter, checkpoint, budgets, and run history. Overlapping
    due ticks coalesce onto one active run per schedule. Expired leases
    are reclaimed on the next tick or worker restart.
  - Fetch only allowlisted HTTPS hosts. Redirects and DNS answers are
    re-checked. Private, loopback, link-local, and metadata addresses
    are blocked. Downloaded text is untrusted data, never instructions.
  - A changed source page creates a proposal with URL, title, retrieved
    time, excerpt hash, and version applicability. It does not update
    production definitions or scoring weights. An unavailable source is
    marked stale, not false.
  - Proposal states are `DRAFT`, `IN_REVIEW`, `APPROVED`, `REJECTED`,
    `PUBLISHED`. Author and reviewer must be distinct humans. Agents
    cannot approve or publish their own work. Failed regression fixtures
    block publish. Publish in this slice records the review decision; it
    does not swap identification indexes or bind remediation.
  - Replay and calibration run in shadow mode against labeled holdout
    data split by time. Reports include precision, recall, abstention,
    coverage, reliability bins, and Brier score. They never write
    production weights.
  - Carry event-scoped proposals and feedback on existing
    `GET /events/{id}?include=proposals,feedback`. Agent, proposal, and
    replay collections use lab HTTP paths that are **not** added to the
    frozen OpenAPI file.
- **Consequences:** NOC can show Agents, Proposals, and Replay on the
  existing ink-navy chrome. Remediation binding (OI-007) and hardening
  (OI-008) stay later. Published knowledge and `/knowledge` stay out of
  this slice. Not Phase 10.
