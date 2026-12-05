# ADR-0054 — Operational Intelligence remediation binding

- **Status:** Accepted (Product UI, ITSM-OI-007, 2026-12-05 America/Phoenix)
- **Context:** Events already persist UCEM extras (ADR-0045), unpublished
  definitions (ADR-0047), identification assessments (ADR-0049), typed
  edges (ADR-0050), RCA/impact plus ITSM links (ADR-0052), and scheduled
  agents (ADR-0053). Spec §10 and §15 phase 7 require binding catalog
  `AUTO_REMEDIATION` triage metadata to governed remediation with
  approval, target authorization, independent verification, retry cap,
  rollback audit, and no child auto-clear. OpenAPI stays `0.9.0-phase9`.
  Execute stays mocked. No live LLM. No live connectors.
- **Decision:**
  - Add FORCE RLS tables `intelligence.remediation_suggestions` and
    `intelligence.remediation_attempts`. Tenant comes from the JWT GUC
    only. Composite FKs keep rows inside one tenant.
  - `AUTO_REMEDIATION` (`NO` / `REVIEW` / `CONDITIONAL`) remains triage
    metadata copied from the matched unpublished definition. `NO` never
    becomes executable. `REVIEW` and `CONDITIONAL` become `CANDIDATE`
    only when identification is `IDENTIFIED` and score ≥ 90. High
    confidence is never authorization.
  - Lifecycle follows spec §10: `NOT_EVALUATED` → `CANDIDATE` →
    `AWAITING_APPROVAL` → `APPROVED` → `EXECUTING` → `VERIFYING` →
    `SUCCESS` / `FAILED` / `ROLLED_BACK`; also `REJECTED`, `EXPIRED`,
    `CANCELLED`. Bind an existing G8 `approval.decisions` row. Call the
    existing mocked `create_execution` / `create_validation` path. Do
    not edit the execution router or runner. Do not enable live or
    unmanaged targets.
  - Approval binds exact package digest, lab target, and parameter
    digest. Expiry, parameter change, artifact change, or target
    mismatch invalidate the bind. Targets must be predefined lab
    fixtures from the mock runner allowlist.
  - Independent validation is required after a successful mocked exit.
    Process exit alone is not recovery. Verification failure leaves
    related events open. Rollback requests are audited even when the
    bound revision marks rollback not applicable.
  - Retry cap (`max_attempts`, default 3) stops further mocked execute.
    Duplicate execute requests reuse the prior attempt. Parent recovery
    and successful mocked execute never clear child events.
  - Carry event-scoped suggestions on existing
    `GET /events/{id}?include=remediation`. Collection paths
    `/intelligence/remediations` are lab HTTP and are **not** added to
    the frozen OpenAPI file.
- **Consequences:** NOC can show a Remediation view and Desk can list
  suggestion status on the existing ink-navy chrome. Hardening (OI-008)
  stays later. Published knowledge and `/knowledge` stay out of this
  slice. Not Phase 10.
