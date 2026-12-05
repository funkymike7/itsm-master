# ADR-0040 — Lab Kubernetes knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-005, 2026-12-04 America/Phoenix)
- **Context:** After Windows (ITSM-KNW-003) and Linux (ITSM-KNW-004), the
  owner asked for the same 200-issue pattern for Kubernetes. OpenAPI
  already has article list/read and hybrid search. `/knowledge` is
  read-only. Articles are lab/synthetic, not certified Kubernetes
  runbooks.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-K8S-0001`–`KB-K8S-0200`,
    `platform=kubernetes`, `version=lab`) from
    `itsm_api.knowledge_corpus.kubernetes`. Stable UUIDs via uuid5.
  - Keep `/knowledge` list, search, and detail. Add a Kubernetes
    platform filter. No authoring. No Execute control.
  - Diagnostic text forbids kubectl exec, live API, and unmanaged
    targets. Publication is not execution authorization. Uncertainty:
    synthetic lab knowledge.
  - OpenAPI stays `0.9.0-phase9`. Network and other platform corpora
    wait for later tasks.
- **Consequences:** Desk and catalog search can return Kubernetes hits
  for Alpha. Beta remains isolated. This is not ITIL or model
  correctness and not Phase 10.
