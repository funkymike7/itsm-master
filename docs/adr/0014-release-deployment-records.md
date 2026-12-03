# ADR-0014 — Release and deployment records are not execute

- **Status:** Accepted (Phase 7, ITSM-REL-001)
- **Context:** Spec §16 lists release/deployment as a practice. Phase 5
  (ADR-0008/0009) already compiled live execute out. Linking a change to a
  release must not become a back door to `POST /executions`, kubectl, or
  cloud apply. Environment is lab-only (D66).
- **Decision:** Releases live in `change.releases` with optional
  `change_id` (same-tenant composite FK). Deployments are child rows with
  `target_ref` as an inventory id or synthetic label, `status`
  `recorded` / `succeeded` / `failed`, and **`mutated` always false**
  (`CHECK (mutated = FALSE)`). Non-`lab` environment is
  `400 invalid_request`. Unmanaged hosts, URLs, IPs, and command-like
  `target_ref` values are rejected. Completing a release does not call
  `POST /executions` or any connector. Tenant from JWT. Body `tenant_id`
  ignored. FORCE RLS. Audit fail-closed (`503`). Outbox:
  `release.created`, `release.completed`, `deployment.recorded`.
- **Consequences:** These rows are tracking records, not a CD pipeline.
  Forms, dashboards, and improvement stay out of this change. Live and
  unmanaged-target execute stay disabled.
