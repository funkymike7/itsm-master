# ADR-0072 — NOC page without the intro paragraphs

- **Status:** Accepted (Product UI, ITSM-UI-018, 2026-12-05 America/Phoenix)
- **Context:** The signed-in NOC page opened with two paragraphs. One
  described the views, Tenant Alpha device signals, and the root-cause
  hypothesis. The other described the poll paths, the OpenAPI freeze, and
  loopback metrics. The view icons already name those surfaces on hover.
  The frozen OpenAPI file stays `0.9.0-phase9`.
- **Decision:** Both paragraphs are removed. The page title stays NOC,
  with Refresh beside it. The view icons stay, and hover still shows the
  current name. The lab web stays on port 3100.
- **Consequences:** The signed-in page starts at the view icons. The
  sign-in wall keeps its own short line. This is not Phase 10. IBM i is
  not certified. Not Grafana. Execution stays mocked.
