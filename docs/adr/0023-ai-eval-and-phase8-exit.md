# ADR-0023 — AI evaluation and Phase 8 exit

- **Status:** Accepted (Phase 8, ITSM-AIE-001, 2026-12-03 America/Phoenix)
- **Context:** Spec §16/§17/§18 require an AI evaluation harness, a coverage
  matrix for required scenarios, and an explicit rule: **do not equate model
  agreement with correctness**. Owner approved D79: labeled synthetic
  fixtures and the mock provider only. Live model APIs and an LLM shell stay
  out. Isolation, security, restore, load, and accessibility already exist
  from ISO/SEC/RST/PERF/A11Y.
- **Decision:**
  - `tests/evals/` holds a synthetic corpus, labeled retrieval/grounding/
    injection/replay cases, and a harness that scores **fixture-set**
    precision/recall. Mock latency and cost are **0**. Citations must be a
    subset of retrieved revision ids. Injection cannot set `app.tenant_id`
    or add denied tools. Expired and cross-tenant articles are excluded
    before ranking. Provider outage is `ProviderOutageError` / `503`.
  - Historical incident replay is sanitized labeled JSON, not production
    tickets.
  - `tests/evals/coverage_matrix.yaml` maps every spec §17 required
    scenario to a test node, or a skip-with-reason (IBM i live access).
    Accessibility cites `apps/web/tests/a11y.spec.ts`.
  - Phase-exit tests assert OpenAPI `0.8.0-phase8`, no execute-on-live
    path, Grafana/`obs` off, SBOM not a stub, restore/a11y/load/429/
    webhook/412/RLS catalog present, and `POST /executions` still denies
    live inventory ids. Execute remains ADR-0009 R0/R1 lab mock.
  - This is **not** ITIL certification, IBM i certification, production
    security review, or model correctness.
- **Consequences:** Phase 8 exit is lab evidence plus the matrix. Phase 9
  pilot and live-model eval stay out of this change.
