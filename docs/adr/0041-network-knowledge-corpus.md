# ADR-0041 — Lab Network knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-006, 2026-12-04 America/Phoenix)
- **Context:** After Windows, Linux, and Kubernetes corpora, the owner
  asked for the same 200-issue pattern for Network. OpenAPI already has
  article list/read and hybrid search. `/knowledge` is read-only.
  Articles are lab/synthetic, not certified vendor runbooks.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-NET-0001`–`KB-NET-0200`,
    `platform=network`, `version=lab`) from
    `itsm_api.knowledge_corpus.network`. Stable UUIDs via uuid5.
  - Keep `/knowledge` list, search, and detail. Add a Network platform
    filter. No authoring. No Execute control.
  - Diagnostic text forbids SSH, SNMP write, and unmanaged targets.
    Publication is not execution authorization. Uncertainty: synthetic
    lab knowledge.
  - OpenAPI stays `0.9.0-phase9`. Database and other platform corpora
    wait for later tasks.
- **Consequences:** Desk and catalog search can return Network hits for
  Alpha. Beta remains isolated. This is not ITIL or model correctness
  and not Phase 10.
