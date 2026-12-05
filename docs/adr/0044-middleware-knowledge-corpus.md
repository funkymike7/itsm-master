# ADR-0044 — Lab Middleware knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-009, 2026-12-04 America/Phoenix)
- **Context:** After Windows, Linux, Kubernetes, Network, Database, and
  iSeries corpora, the owner asked for the same 200-issue pattern for
  Middleware. OpenAPI already has article list/read and hybrid search.
  `/knowledge` is read-only. Articles are lab/synthetic, not certified vendor
  runbooks. IBM i is not certified.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-MDW-0001`–`KB-MDW-0200`,
    `platform=middleware`, `version=lab`) from
    `itsm_api.knowledge_corpus.middleware`. Stable UUIDs via uuid5.
  - Keep `/knowledge` list, search, and detail. Add a Middleware
    platform filter. No authoring. No Execute control.
  - Diagnostic text forbids SSH, live JVM attach, and unmanaged targets.
    Publication is not execution authorization. Uncertainty: synthetic
    lab knowledge; not a certified vendor runbook.
  - OpenAPI stays `0.9.0-phase9`. Application and other platform corpora
    wait for later tasks.
- **Consequences:** Desk and catalog search can return Middleware hits
  for Alpha. Beta remains isolated. This is not ITIL, IBM i, or vendor
  correctness and not Phase 10.
