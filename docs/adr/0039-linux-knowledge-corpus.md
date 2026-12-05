# ADR-0039 — Lab Linux knowledge corpus

- **Status:** Accepted (Product UI, ITSM-KNW-004, 2026-12-04 America/Phoenix)
- **Context:** After ITSM-KNW-003 (Windows), the owner asked for the same
  200-issue pattern for Linux. OpenAPI already has article list/read and
  hybrid search. `/knowledge` is read-only. Articles are lab/synthetic,
  not certified distro runbooks.
- **Decision:**
  - Seed **200** published Alpha articles (`KB-LNX-0001`–`KB-LNX-0200`,
    `platform=linux`, `version=lab`) from
    `itsm_api.knowledge_corpus.linux`. Stable UUIDs via uuid5.
  - Keep `/knowledge` list, search, and detail. Add a Linux platform
    filter. No authoring. No Execute control.
  - Diagnostic text forbids SSH/Ansible/live hosts. Publication is not
    execution authorization. Uncertainty: synthetic lab knowledge.
  - OpenAPI stays `0.9.0-phase9`. Kubernetes and other platform corpora
    wait for later tasks.
- **Consequences:** Desk and catalog search can return Linux hits for
  Alpha. Beta remains isolated. This is not ITIL or model correctness
  and not Phase 10.
