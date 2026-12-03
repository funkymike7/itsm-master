# ADR-0020 — Lab restore drill

- **Status:** Accepted (Phase 8, ITSM-RST-001, 2026-12-03 America/Phoenix)
- **Context:** Spec §14/§16/§17 require protected backups and a tested
  restore. The lab already had `task backup` (`pg_dump -Fc`) and a runbook.
  CI did not dump or restore. Owner approved D77: keep D10 lab numbers;
  production RPO/RTO stay deferred (spec §20).
- **Decision:**
  - Automated drill dumps `itsm` with `pg_dump -Fc` and restores into a
    **second** database (`itsm_restore`). CI does not `docker compose down
    -v` and does not restore onto the live shared volume.
  - After restore, FORCE RLS catalog (ISO-001) still holds, `itsm_app`
    remains `NOBYPASSRLS`, empty GUC hides tenant rows, and
    `GET /api/v1/incidents` for tenant-alpha and tenant-beta succeeds
    without cross-tenant leakage.
  - Dumps stay out of git (`backups/` gitignored) and are **not** uploaded
    as CI artifacts. Container-local dump files are deleted after restore.
  - Lab RPO = last successful `pg_dump`. Lab RTO = Compose rebuild +
    `pg_restore` + isolation tests. Production numbers are not invented.
  - SeaweedFS / profile `objects` is not drilled (profile stays off).
- **Consequences:** This is the Phase 8 DR gate, not a certified continuity
  practice. Load, a11y, and AI eval stay out of this change. Live execute
  stays disabled. OpenAPI remains `0.8.0-phase8`.
