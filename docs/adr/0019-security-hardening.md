# ADR-0019 — Phase 8 security hardening

- **Status:** Accepted (Phase 8, ITSM-SEC-001, 2026-12-03 America/Phoenix)
- **Context:** Spec §14 requires rate limits, webhook replay protection, IDOR
  denial, SSRF/upload inventory, and a real SBOM. JWT `POST /events` already
  uses Idempotency-Key. SBOM was a stub (`x-itsm-stub: true`). Owner approved
  D74 in-process limits, D76 generated CycloneDX, D80 HMAC webhook, D81 no
  Sigstore.
- **Decision:**
  - In-process sliding window keyed by `(tenant_id, subject)`. Defaults 60
    POST / 300 GET per 60s (`ITSM_RATE_LIMIT_POST` / `ITSM_RATE_LIMIT_GET`).
    Exempt `GET /health` and `GET /ready`. Exceeded → `429` RFC 9457
    `rate_limited` with `Retry-After`. Unauthenticated requests are not given
    an anonymous bucket; they keep the existing 401 from identity. No Valkey.
  - `POST /events/webhook` (and `/api/v1/events/webhook`) verifies
    HMAC-SHA256 over `timestamp.nonce.tenant_id.raw_body`. Tenant is in the
    signed material so a shared lab secret cannot swap tenants. JWT
    `POST /events` is unchanged. Missing `ITSM_EVENT_HMAC_SECRET` → `503`.
    Replay of the same nonce returns the original event (`200`).
  - Concurrent PATCH with the same `If-Match` returns `412 precondition_failed`.
  - CycloneDX 1.6 is generated from `uv.lock` and `pnpm-lock.yaml`. The stub
    marker is removed. Package SHA-256 stays D36; no Sigstore.
- **Consequences:** Restore, load, a11y, and AI eval stay out of this change.
  No upload API, Grafana, Valkey, or live execute. OpenAPI remains
  `0.8.0-phase8`. Alembic **0031** adds `integration.webhook_nonces` with
  FORCE RLS.
