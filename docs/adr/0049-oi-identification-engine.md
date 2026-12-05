# ADR-0049 — Operational Intelligence identification engine

- **Status:** Accepted (Product UI, ITSM-OI-003, 2026-12-04 America/Phoenix)
- **Context:** ITSM-OI-002 imported 1695 unpublished draft definitions into
  schema `intelligence`. Events already persist UCEM extras on
  `events.normalized.extensions` (ITSM-OI-001). Identification must match
  events to those definitions without publishing them as `/knowledge`
  articles, without averaging the six OI scorecards, and without Execute.
  OpenAPI stays `0.9.0-phase9`. Azure knowledge (ADR-0048 / PR #76) is a
  separate program.
- **Decision:**
  - Add append-only `intelligence.assessments` (FORCE RLS). Reanalysis
    inserts a new row; earlier assessments stay.
  - Rank with the identification scorecard in source spec §5.1
    (25/15/15/10/15/10/5/5). Coverage = available weight / 100. Minimum
    coverage 60%, top-candidate margin 10 points, plus a discriminating
    code or literal pattern match before IDENTIFIED.
  - Decisions: IDENTIFIED, AMBIGUOUS, UNKNOWN, PENDING, FAILED.
  - Call the existing in-process mock AI gateway. If the provider is down
    or the mock output has no candidate scores, mark LLM evidence
    unavailable (`llm_score` null). Do not fabricate an LLM score. Do not
    add a live LLM client.
  - Store the other five scorecards as independent `not_computed` records.
    Never average them into a permission or Execute decision.
  - `AUTO_REMEDIATION` on a matched definition is copied as metadata only.
  - No new HTTP routes. Numeric error codes are scoped by product label;
    they are not global keys. IBM i catalog strings stay uncertified labels.
- **Consequences:** Lab events can be identified against unpublished
  definitions. Event graph, RCA, scheduled agents, and remediation binding
  stay later phases. Published knowledge and Azure/AWS KB stay out of this
  slice. Not Phase 10.
