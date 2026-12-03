# ADR-0015 — Versioned forms; no arbitrary executable expressions

- **Status:** Accepted (Phase 7, ITSM-FRM-001)
- **Context:** Spec §5/§13 catalog offerings already store `form_schema`
  JSONB. Low-code designers must not become an expression or remote-code
  channel. Request create must fail closed against a published revision.
- **Decision:** Immutable rows in `catalog.form_revisions` (`draft` /
  `published` / `retired`). Document is a JSON Schema **subset** (types,
  required, enum, min/max, pattern, `if`/`then` as data). Remote `$ref`,
  `javascript:`, expression languages, and executable URIs are rejected
  on create and publish. At most one published revision per offering.
  `POST /requests` validates `form_values` against that revision
  (`400 invalid_form`). `POST …/forms/{revision}/test` validates a sample
  without creating a request. Tenant from JWT. Body `tenant_id` ignored.
  FORCE RLS. Audit fail-closed (`503`). Outbox: `form.revision_created`,
  `form.revision_published`.
- **Consequences:** No form designer UI. No `apps/web`. Forms do not
  authorize execute. Dashboards and improvement stay out of this change.
