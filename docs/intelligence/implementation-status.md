# Operational Intelligence — implementation status

Last updated: 2026-12-04 (America/Phoenix)

| Phase | Status | Evidence |
|---|---|---|
| 0 Repository audit, mapping, plan | complete | `docs/intelligence/current-state.md`, `field-mapping.md` |
| 1 Common event schema / adapter | **ITSM-OI-001** | ADR-0045, migration `0032`, `modules/events/adapter.py` |
| 2 Knowledge / definition import | not started | 1695 catalog rows inventoried; not published articles |
| 3 Identification engine | not started | — |
| 4 Event graph | not started | — |
| 5 RCA, impact, ITSM links | not started | — |
| 6 Scheduled agents | not started | — |
| 7 Remediation binding | not started | Execute stays mocked |
| 8 Hardening / rollout | not started | — |

## Phase 0 decisions (owner: all yes, 2026-12-04 America/Phoenix)

- No OpenAPI edit in this slice; keep `0.9.0-phase9`.
- Catalogs are unpublished operational definitions, not `/knowledge` articles.
- Implement Phase 1 adapter before catalog import.
- Keep today's unique fingerprint key; `condition_fingerprint` is extra and not unique.
- Acknowledge/close lifecycle waits; ingest stays `open` / `cleared`.
- Application KB and OI catalogs are different programs. Application KB waits
  for middleware knowledge to land. OI-001 does not start it.

## Constraints

Hash-to-vector embeddings stay. No GPU. No live LLM. No Execute.
`AUTO_REMEDIATION` is triage metadata only. IBM i is not certified.
