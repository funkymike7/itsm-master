# ADR-0046 — Lab Application knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-010, 2026-12-04 America/Phoenix)
- **Context:** After Windows, Linux, Kubernetes, Network, Database,
  iSeries, and Middleware corpora, the owner asked for the same
  200-issue pattern for Application. OpenAPI already has article
  list/read and hybrid search. `/knowledge` is read-only. Articles are
  lab/synthetic, not certified vendor runbooks and not Operational
  Intelligence error catalogs. IBM i is not certified. Azure and AWS
  corpora wait.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-APP-0001`–`KB-APP-0200`,
    `platform=application`, `version=lab`) from
    `itsm_api.knowledge_corpus.application`. Stable UUIDs via uuid5.
  - Keep `/knowledge` list, search, and detail. Add an Application
    platform filter. No authoring. No Execute control.
  - Diagnostic text forbids SSH, live process attach, and unmanaged
    targets. Publication is not execution authorization. Uncertainty:
    synthetic lab knowledge; not a certified vendor runbook; not an
    Operational Intelligence error catalog.
  - OpenAPI stays `0.9.0-phase9`. Azure and AWS platform corpora wait
    for later tasks.
- **Consequences:** Desk and catalog search can return Application hits
  for Alpha. Beta remains isolated. This is not ITIL, IBM i, or vendor
  correctness and not Phase 10.
