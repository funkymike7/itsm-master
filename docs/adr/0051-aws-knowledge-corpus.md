# ADR-0051 — Lab AWS knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-012, 2026-12-04 America/Phoenix)
- **Context:** After Windows, Linux, Kubernetes, Network, Database,
  iSeries, Middleware, Application, and Azure corpora, the owner asked
  for the same 200-issue pattern for AWS. OpenAPI already has article
  list/read and hybrid search. `/knowledge` is read-only. Articles are
  lab/synthetic, not certified vendor runbooks and not Operational
  Intelligence error catalogs. IBM i is not certified. ADR-0048 is Azure.
  ADR-0049 is identification. ADR-0050 is the in-progress event graph
  and is not this slice.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-AWS-0001`–`KB-AWS-0200`,
    `platform=aws`, `version=lab`) from
    `itsm_api.knowledge_corpus.aws`. Stable UUIDs via uuid5.
  - Keep `/knowledge` list, search, and detail. Add an AWS platform
    filter. No authoring. No Execute control.
  - Diagnostic text forbids aws login, live AWS API, SSH, and unmanaged
    targets. Publication is not execution authorization. Uncertainty:
    synthetic lab knowledge; not a certified vendor runbook; not an
    Operational Intelligence error catalog.
  - OpenAPI stays `0.9.0-phase9`. No further platform corpus in this
    task.
- **Consequences:** Desk and catalog search can return AWS hits for
  Alpha. Beta remains isolated. This is not ITIL, IBM i, or vendor
  correctness and not Phase 10.
