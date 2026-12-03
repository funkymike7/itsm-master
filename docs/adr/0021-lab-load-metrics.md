# ADR-0021 — Lab load tests and loopback `/metrics`

- **Status:** Accepted (Phase 8, ITSM-PERF-001, 2026-12-03 America/Phoenix)
- **Context:** Spec §16/§17 require lab load and documented budgets. ADR-0007
  deferred Prometheus `/metrics`. Owner approved D73 (`GET /metrics` without
  Grafana), D78 (pytest + concurrent httpx, no k6/locust), D82
  (unauthenticated on loopback only). Compose profile `obs` stays off.
- **Decision:**
  - Lab load uses pytest and concurrent httpx against the ASGI app with
    synthetic JWTs. Mix: warm `GET /health`, then `GET /incidents`,
    `GET /dashboards/executive`, and JWT `POST /events` under the in-process
    rate limit. 20 concurrent subjects. No execute, live connectors, or IBM i.
  - Lab budgets (CI hardware, **not** production SLOs): p95 `GET /health`
    < 150ms (sequential samples; GitHub-hosted runners exceeded 50ms when
    40 concurrent health probes queued on BaseHTTPMiddleware after a full
    suite); p95 `GET /incidents` list < 300ms; p95 `GET /dashboards/executive`
    < 500ms; error rate < 1% excluding intentional 404s. Pytest already
    runs `tests/performance`; CI does not re-run that folder after the
    suite.
  - `GET /metrics` (and `/api/v1/metrics`) returns Prometheus text. Labels
    are only `method`, `route_template`, `status_class`. No tenant, subject,
    user, incident id, or CI name. Histogram uses a few buckets. Rate-limit
    rejects have a dedicated counter. Unauthenticated on loopback; other
    peers get `404`. Production scrapes must add auth (not this lab).
  - No Grafana, Loki, Prometheus, or k6/locust process. Profile `obs` stays
    off.
- **Consequences:** Accessibility and AI eval stay out of this change. Live
  execute stays disabled. OpenAPI remains `0.8.0-phase8`.
