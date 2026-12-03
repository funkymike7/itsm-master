# API contracts

Source of truth for the Phase 1 HTTP API: `openapi.yaml` (OpenAPI 3.1).

The FastAPI process serves this file at `/openapi.json`. Contract tests require the served document to match this file.

Canonical routes:

- Liveness/readiness: process-root `/health` and `/ready`
- Identity and tenancy: `/api/v1/me`, `/api/v1/tenants` (aliases without the prefix also work)

Reserved Phase 2+ paths are not listed here and must not have handlers.
