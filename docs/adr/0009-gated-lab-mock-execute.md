# ADR-0009 — Gated lab mock execute

- **Status:** Accepted (Phase 5, ITSM-EXE-001)
- **Context:** ADR-0008 compiled execute out. Spec §9–§10 require an isolated
  runner that independently verifies artifact digest, approval, target,
  parameters, policy version, expiry, and change window before any state
  change. Owner approved Phase 5 on lab mocks only.
- **Decision:** `POST /executions` may create an `automation.executions` row
  only when identity, audit, fail-closed policy, G8 `authorize_execution`,
  lab environment, risk R0/R1, and a predefined mock fixture all pass.
  The mock adapter stays `EXECUTE_ENABLED = False`. The coordinator passes a
  one-shot in-process `ExecutionGrant`; direct SDK/LLM callers cannot mint it.
  R0 collects diagnostics. R1 flips the in-memory `ci-lab-workload-r1`
  fixture. No Docker socket, host subprocess, network client, real connector,
  or unmanaged target. Incident state does not auto-transition.
- **Consequences:** ADR-0008 remains accepted for ungated, unreviewed, non-lab,
  and live paths. Independent recovery validation is a later task (VAL-001).
