# ADR-0008 — Execution mocked and state-change disabled

- **Status:** Accepted (Phase 1 non-negotiable)
- **Context:** Spec: no LLM shell access; mocks/read-only first; state-changing actions are later, reviewed, lab-only.
- **Decision:** No execution routes in FOUND-001. Later, `POST /api/v1/executions` returns RFC 9457 `403` with `code: execution_disabled`. Mock adapter `execute` stays compiled out.
- **Consequences:** CI and unit tests fail if an `/executions` route is registered in this task.
