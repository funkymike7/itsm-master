# ADR-0002 — Modular monolith for core ITSM

- **Status:** Accepted (Phase 1 architecture package, 2026-12-02 America/Phoenix)
- **Context:** Spec §3: avoid premature microservices; keep domain ownership so extraction is later possible.
- **Decision:** One FastAPI process owns identity, tenancy, audit, outbox, and (from Phase 2) ITSM domains as Python packages under `apps/api/src/itsm_api/modules/`. AI gateway, integration worker, and execution coordinator remain separately deployable stubs. Next.js is a separate process (FOUND-004).
- **Consequences:** FOUND-001 ships only the API health surface plus tenancy/identity projections. No network hop between domain writes and audit in Phase 1–2.
