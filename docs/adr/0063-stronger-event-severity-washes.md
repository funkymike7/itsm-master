# ADR-0063 — Stronger event-stream severity colors

- **Status:** Accepted (Product UI, ITSM-UI-010, 2026-12-05 America/Phoenix)
- **Context:** ADR-0033 put a light wash on each event row. Critical, major,
  warning, and minor were all pale warm tints, so the stream was hard to
  scan. Status badges and other screens still use the lighter tokens.
- **Decision:** The event stream rows, identified by `data-severity`, use
  a red critical wash, an orange major wash, a lighter orange minor wash,
  and a yellow warning wash, each with a dark inset bar. The open stream
  lists severity alphabetically, so warning is last. Cleared and closed
  events leave that view. Body text stays `#122033`. Severity and status
  remain words in the row. Info stays the muted wash. No new API.
  OpenAPI stays `0.9.0-phase9`. The lab web stays on port 3100.
- **Consequences:** The four named severities are distinguishable on the
  event stream. This is not Grafana and not Phase 10. IBM i is not
  certified.
