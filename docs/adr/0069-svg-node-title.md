# ADR-0069 — SVG node titles are one string

- **Status:** Accepted (Product UI, ITSM-UI-015, 2026-12-05 America/Phoenix)
- **Context:** The architecture map and the relationship graph put a
  display id, a name, and a class on separate children of an SVG
  `<title>`. React's server renderer writes an SVG title only when it
  has one child, so the server HTML had an empty title. The client
  rendered the text, and hydration failed on the node `CI-EST-WIN-VM-01`.
  The frozen OpenAPI file stays `0.9.0-phase9`.
- **Decision:** Each node title is one string. The architecture title is
  the display id, name, and class. The relationship title is the display
  id, summary, and severity. The lab web stays on port 3100.
- **Consequences:** The hover title matches the server HTML. This is not
  Phase 10. IBM i is not certified. Not Grafana. Execution stays mocked.
