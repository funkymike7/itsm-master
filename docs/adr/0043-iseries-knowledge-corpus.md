# ADR-0043 — Lab iSeries knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-008, 2026-12-04 America/Phoenix)
- **Context:** After Windows, Linux, Kubernetes, Network, and Database
  corpora, the owner asked for the same 200-issue pattern for iSeries.
  OpenAPI already has article list/read and hybrid search. `/knowledge`
  is read-only. Articles are lab/synthetic. IBM i is not certified.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-ISE-0001`–`KB-ISE-0200`,
    `platform=iseries`, `version=lab`) from
    `itsm_api.knowledge_corpus.iseries`. Stable UUIDs via uuid5.
  - Keep `/knowledge` list, search, and detail. Add an iSeries platform
    filter. No authoring. No Execute control.
  - Diagnostic text forbids 5250, live QSYS, and unmanaged targets.
    Publication is not execution authorization. Uncertainty: synthetic
    lab knowledge; IBM i is not certified.
  - OpenAPI stays `0.9.0-phase9`. Middleware and other platform corpora
    wait for later tasks.
- **Consequences:** Desk and catalog search can return iSeries hits for
  Alpha. Beta remains isolated. This is not ITIL or IBM i correctness
  and not Phase 10.
