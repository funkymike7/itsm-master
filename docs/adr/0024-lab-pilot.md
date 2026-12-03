# ADR-0024 — Phase 9 lab/pilot, not production

- **Status:** Accepted (Phase 9, ITSM-PLT-001, 2026-12-03 America/Phoenix)
- **Context:** Spec §16 Phase 9 is a controlled lab/pilot with feedback,
  defect fixes, packaging, and operational documentation. Spec §1 and §14
  keep production activation as a separate security-reviewed milestone.
  Owner Michael Funke approved D85–D99 on 2026-12-03 (America/Phoenix).
  Sequence: PLT → FBK → FIX → PKG → OPS.
- **Decision:**
  - This phase is a **lab/pilot**. Synthetic tenants `tenant-alpha` and
    `tenant-beta` only. No real customer records.
  - `POST /executions` stays ADR-0009 R0/R1 lab mock. Live inventory ids
    stay denied. No LLM shell. IBM i stays uncertified.
  - Grafana/`obs` stays off (D87). No Helm/k8s/terraform (D86). No
    registry push (D88). No domain UI (D91). Mock provider only (D92).
  - OpenAPI **`0.9.0-phase9`**. Charter: `docs/runbooks/pilot.md`. Gaps:
    `docs/pilot-gap-catalog.md`. Walkthrough:
    `tests/integration/test_phase9_pilot.py`.
  - This is **not** ITIL certification, IBM i certification, production
    security review, or model correctness.
- **Consequences:** FBK/FIX/PKG/OPS stay out of this change. Independent
  security review and production RPO/RTO remain deferred (D93/D94).
