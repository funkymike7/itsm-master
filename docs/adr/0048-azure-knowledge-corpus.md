# ADR-0048 — Lab Azure knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-011, 2026-12-04 America/Phoenix)
- **Context:** After Windows, Linux, Kubernetes, Network, Database,
  iSeries, Middleware, and Application corpora, the owner asked for the
  same 200-issue pattern for Azure. OpenAPI already has article
  list/read and hybrid search. `/knowledge` is read-only. Articles are
  lab/synthetic, not certified vendor runbooks and not Operational
  Intelligence error catalogs. IBM i is not certified. AWS corpus waits.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-AZU-0001`–`KB-AZU-0200`,
    `platform=azure`, `version=lab`) from
    `itsm_api.knowledge_corpus.azure`. Stable UUIDs via uuid5.
  - Keep `/knowledge` list, search, and detail. Add an Azure platform
    filter. No authoring. No Execute control.
  - Diagnostic text forbids az login, live Azure API, SSH, and unmanaged
    targets. Publication is not execution authorization. Uncertainty:
    synthetic lab knowledge; not a certified vendor runbook; not an
    Operational Intelligence error catalog.
  - OpenAPI stays `0.9.0-phase9`. AWS platform corpus waits for a later
    task.
- **Consequences:** Desk and catalog search can return Azure hits for
  Alpha. Beta remains isolated. This is not ITIL, IBM i, or vendor
  correctness and not Phase 10.
