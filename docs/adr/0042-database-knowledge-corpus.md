# ADR-0042 — Lab Database knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-007, 2026-12-04 America/Phoenix)
- **Context:** After Windows, Linux, Kubernetes, and Network corpora,
  the owner asked for the same 200-issue pattern for Database. OpenAPI
  already has article list/read and hybrid search. `/knowledge` is
  read-only. Articles are lab/synthetic, not certified vendor runbooks.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-DB-0001`–`KB-DB-0200`,
    `platform=database`, `version=lab`) from
    `itsm_api.knowledge_corpus.database`. Stable UUIDs via uuid5.
  - Keep `/knowledge` list, search, and detail. Add a Database platform
    filter. No authoring. No Execute control.
  - Diagnostic text forbids live SQL, SSH, and unmanaged targets.
    Publication is not execution authorization. Uncertainty: synthetic
    lab knowledge.
  - OpenAPI stays `0.9.0-phase9`. iSeries and other platform corpora
    wait for later tasks.
- **Consequences:** Desk and catalog search can return Database hits for
  Alpha. Beta remains isolated. This is not ITIL or model correctness
  and not Phase 10.
