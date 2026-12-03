# ADR-0025 — Phase 9 exit; still not production

- **Status:** Accepted (Phase 9, ITSM-OPS-001, 2026-12-03 America/Phoenix)
- **Context:** ADR-0024 chartered the lab/pilot. PLT/FBK/FIX/PKG are on
  `main`. Spec §16 Phase 9 ends with operational documentation. Spec §1
  and §14 keep production activation as a separate security-reviewed
  milestone. Owner approved D85–D99, including D93 deferred independent
  security review.
- **Decision:**
  - Phase 9 **lab/pilot exit** is operator docs + traceability + exit
    tests. OpenAPI stays **`0.9.0-phase9`**. Lab package version matches.
  - `POST /executions` stays ADR-0009 R0/R1 lab mock. Live inventory ids
    stay denied. No LLM shell. IBM i stays uncertified.
  - Grafana/`obs` stays off (D87). No Helm/k8s/terraform (D86). No
    registry push (D88). No domain UI (D91). Mock provider only (D92).
  - Independent security review remains **deferred** (D93). Production
    RPO/RTO remains **deferred** (D94). This ADR does **not** authorize
    production activation or Phase 10.
  - Operator handbook: `docs/runbooks/operations.md`. Traceability:
    `docs/traceability.md`. Exit tests:
    `tests/integration/test_phase9_exit.py`.
  - This is **not** ITIL certification, IBM i certification, production
    security review, or model correctness.
- **Consequences:** Charter ADR-0024 stays the in/out-of-scope record.
  Isolation catalog, 429/HMAC/412, SBOM, restore, load, axe, and eval
  remain required in default CI. Live/`ITSM_LIVE_*` stay skip in default
  CI.
