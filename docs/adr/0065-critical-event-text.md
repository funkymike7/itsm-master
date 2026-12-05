# ADR-0065 — White text on critical event rows

- **Status:** Accepted (Product UI, ITSM-UI-011, 2026-12-05 America/Phoenix)
- **Context:** ADR-0063 set the critical event-stream wash to `#ff3333`.
  Ink-navy type on that red is hard to read.
- **Decision:** Critical event-stream rows, and the links in those rows,
  use white text (`#ffffff`). The red wash stays `#ff3333`. Major,
  warning, and minor rows keep `#122033`. Status badges keep their own
  chip colors. Severity remains a word in the row. No new API. OpenAPI
  stays `0.9.0-phase9`. The lab web stays on port 3100.
- **Consequences:** Critical rows are readable on the event stream. This
  is not Grafana and not Phase 10. IBM i is not certified.
