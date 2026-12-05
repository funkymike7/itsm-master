# Operational Intelligence — implementation status

Last updated: 2026-12-05 (America/Phoenix)

| Phase | Status | Evidence |
|---|---|---|
| 0 Repository audit, mapping, plan | complete | `docs/intelligence/current-state.md`, `field-mapping.md` |
| 1 Common event schema / adapter | **ITSM-OI-001** | ADR-0045, migration `0032`, `modules/events/adapter.py` |
| 2 Knowledge / definition import | **ITSM-OI-002** | ADR-0047, migration `0033`, `modules/intelligence/` |
| 3 Identification engine | **ITSM-OI-003** | ADR-0049, migration `0034`, `identify.py` / `scoring.py` |
| 4 Event graph | complete | PR #79, ADR-0050, migration `0035`, `modules/events/graph.py` |
| 5 RCA, impact, ITSM links | complete | PR #80, ADR-0052, migration `0036`, `rca.py` / `impact.py` / `links.py` |
| 6 Scheduled agents | **ITSM-OI-006** | ADR-0053, migration `0037`, schedules/runs/proposals/replay |
| 7 Remediation binding | **ITSM-OI-007** | ADR-0054, migration `0038`, suggestions bind to mocked execute |
| 8 Hardening / rollout | **ITSM-OI-008** | ADR-0055; isolation tests, `ITSM_OI_ENABLED` rollback, lab runbook. Still no live execute |

## Phase 0 decisions (owner: all yes, 2026-12-04 America/Phoenix)

- No OpenAPI edit in this slice; keep `0.9.0-phase9`.
- Catalogs are unpublished operational definitions, not `/knowledge` articles.
- Implement Phase 1 adapter before catalog import.
- Keep today's unique fingerprint key; `condition_fingerprint` is extra and not unique.
- Acknowledge/close lifecycle waits; ingest stays `open` / `cleared`.
- Application KB and OI catalogs are different programs. OI-002 does not
  edit `knowledge_corpus` or `/knowledge`.

## Constraints

Hash-to-vector embeddings stay. No GPU. No live LLM. Execute stays mocked.
`AUTO_REMEDIATION` is triage metadata only; high confidence is not
authorization. IBM i is not certified.
