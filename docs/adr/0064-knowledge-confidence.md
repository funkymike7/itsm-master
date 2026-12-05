# ADR-0064 — Knowledge confidence on events and incidents

- **Status:** Accepted (Product UI, ITSM-KNW-013, 2026-12-05 America/Phoenix)
- **Context:** Incident detail and the event read already have a summary.
  Published knowledge search returns a hybrid score for that text. The
  lists showed every hit, including weak ones, as a raw score.
- **Decision:** On the incident Knowledge panel and the event read, each
  coinciding article shows a confidence percent from that score. A score
  above 1, from the exact-error boost, displays as 100%. The eight
  strongest hits stay on the record. The percent is red under 25, yellow
  under 50, blue under 75, and green from 75 upward.
  The word stays next to the color. The knowledge library and catalog
  search stay as they are. No new API. OpenAPI stays `0.9.0-phase9`.
  The lab web stays on port 3100.
- **Consequences:** Operators see articles that coincide with the open
  record. This is not a calibrated probability and not Phase 10. IBM i
  is not certified.
