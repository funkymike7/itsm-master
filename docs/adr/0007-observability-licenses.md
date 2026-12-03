# ADR-0007 — Observability licenses

- **Status:** Accepted (D6, 2026-12-02 America/Phoenix)
- **Context:** Grafana OSS and Loki are AGPL-3.0. Prometheus and OpenTelemetry are Apache-2.0. AGPL is acceptable for internal lab use, not for embedding in a commercial product.
- **Decision:** Instrument later with OpenTelemetry and Prometheus `/metrics`. Grafana + Loki stay on optional profile `obs`.
- **Consequences:** FOUND-001 does not add Grafana/Loki/Prometheus processes.
