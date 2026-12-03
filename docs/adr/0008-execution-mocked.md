# ADR-0008 — Execution mocked and state-change disabled

- **Status:** Accepted (Phase 1 non-negotiable). Phase 5 (ADR-0009) opens
  **only** the gated in-process lab mock path. Ungated, unreviewed, non-lab,
  live, and unmanaged-target execute stay compiled out.
- **Context:** Spec: no LLM shell access; mocks/read-only first; state-changing
  actions are later, reviewed, lab-only.
- **Decision:** No execution routes in FOUND-001. Through APR-001,
  `POST /api/v1/executions` returns RFC 9457 `403` with `code: execution_disabled`.
  Mock adapter `execute_approved_action` stays compiled out unless the
  coordinator presents a one-shot in-process grant (ADR-0009).
- **Consequences:** Direct adapter calls, LLM tools, and unmanaged targets
  still fail closed. CI must not treat a boolean flag flip as authorization.
  CON-002 (ADR-0011) opens gated R0 **live-read** on authorized inventory
  only. Live execute, rollback, cancel, and unmanaged-target execute stay
  compiled out. Do not pass live hosts to `POST /executions`.

