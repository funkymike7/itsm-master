# ADR-0038 — Lab Windows knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-003, 2026-12-04 America/Phoenix)
- **Context:** The owner asked for the top 200 Windows issues in the
  Knowledgebase, then the same pattern for other platforms later. OpenAPI
  already has article list/read and hybrid search. `/knowledge` was an
  honest stub. Articles are lab/synthetic, not certified Microsoft
  runbooks.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-WIN-0001`–`KB-WIN-0200`,
    `platform=windows`, `version=lab`) from
    `itsm_api.knowledge_corpus.windows`. Stable UUIDs via uuid5.
  - Replace `/knowledge` with read-only list, search, and detail against
    the existing API. No authoring. No Execute control.
  - Diagnostic text forbids WinRM/JEA/live hosts. Publication is not
    execution authorization. Uncertainty: synthetic lab knowledge.
  - OpenAPI stays `0.9.0-phase9`. Linux, Kubernetes, and other platform
    corpora wait for later tasks.
- **Consequences:** Desk and catalog search can return Windows hits for
  Alpha. Beta remains isolated. This is not ITIL or model correctness
  and not Phase 10.
