# ADR-0011 — Authorized lab R0 live-read

- **Status:** Accepted (Phase 6 exit, ITSM-CON-002)
- **Context:** Spec §9 and §20 require gated, inventory-only reads before any
  live execute. Phase 5 (ADR-0008/0009) already compiled live execute out.
  CON-001 registered connectors and lab inventory. CON-002 opens **R0
  live-read** against listed inventory hosts only.
- **Decision:** `mode=live_read` uses an in-process `FakeTransport` by default
  (no sockets, no cloud SDKs, no host Docker socket). Diagnostics and
  test-connection require a published lab policy, a resolvable environment
  credential **name**, and `labels.host` that survives SSRF checks and matches
  the inventory row. Unlisted targets stay `403 target_not_allowed`. Missing
  credential refs and missing policy fail closed (`503`). Azure/GCP/OCI
  live-read stay `capability_unsupported` (D48 AWS is the implemented family).
  IBM i live XMLSERVICE tests skip with `ibm_i_access_unavailable` and are
  **not** certification. Compose profile `connectors` documents env names and
  stays **off** in default CI. `POST /executions` is unchanged: Phase 5 lab
  mock R0/R1 only. Live inventory ids are not lab execute fixtures.
- **Consequences:** Prompt injection in labels other than `host` cannot
  retarget. Live execute, rollback, cancel, and unmanaged-target execute stay
  compiled out. Do not pass live hosts to `POST /executions`.
