# ADR-0013 — Assets vs configuration items

- **Status:** Accepted (Phase 7, ITSM-AST-001)
- **Context:** Spec §16 lists IT asset as a P1 practice (lifecycle and
  ownership). CMDB items already model topology, class, and source
  identity. Mixing purchase/tag/cost-center data into `cmdb.items` would
  blur discovery records with financial records. Discovery, SAM, and live
  connector inventory stay out of this phase (D65 synthetic lab only).
- **Decision:** Assets live in `cmdb.assets` as **financial/lifecycle
  records**, not configuration items. Unique `(tenant_id, display_id)`
  and `(tenant_id, asset_tag)`. Optional `configuration_item_id` is a
  composite FK to `cmdb.items` in the same tenant; a missing CI is
  `400 invalid_request`. `GET /cmdb/items` does not return assets.
  Lifecycle is server-side: `ordered` → `received` → `in_use` ⇄
  `in_repair` → `retired` → `disposed`. `disposed` is terminal except a
  documented reopen to `retired`. Tenant from JWT. Body `tenant_id`
  ignored. FORCE RLS. Audit fail-closed (`503`). Outbox:
  `asset.registered`, `asset.lifecycle_changed`. Seed synthetic alpha
  rows only. No GL posting. No sync from CON-002 inventory.
- **Consequences:** An asset is not a CI and cannot be executed against.
  `POST /executions` is unchanged. Release, forms, dashboards, and
  improvement stay out of this change.
