# ADR-0010 — Connector registry and authorized lab inventory

- **Status:** Accepted (Phase 6, ITSM-CON-001)
- **Context:** Spec §9 requires a capability-based connector SDK and
  platform adapters. Phase 5 (ADR-0008/0009) already gates execute to
  in-memory lab fixtures. Phase 6 starts with a tenant-scoped registry
  and authorized inventory so later adapters cannot target unlisted hosts.
- **Decision:** Connectors and lab targets live in PostgreSQL
  (`integration.connectors`, `integration.targets`,
  `integration.credential_refs`). Tenant comes from the JWT. Inventory is
  `lab` only. The in-process factory returns `_sdk.mock.MockAdapter` for
  `platform=mock` and `mode=mock`. Unknown platforms and `live_read` raise
  `capability_unsupported`. Credential refs store environment variable
  **names** only, never secret values. Dedicated HTTP `/connectors` and
  `/targets` do not replace `POST /executions`.
- **Consequences:** ADR-0008 and ADR-0009 stay accepted for execute.
  Unlisted targets are `403 target_not_allowed`. Cross-tenant reads are
  `404`. Windows/Linux/Kubernetes/cloud/IBM i adapters and live IO are
  later tasks. Compose profile `connectors` is not added here and stays
  off. No cloud SDKs on the default dependency path.
