# Lab backup and restore

Lab RPO = last successful `pg_dump`. Lab RTO = Compose rebuild +
`pg_restore` + isolation tests (D10 / D77). Production RPO/RTO remain deferred
(spec §20). This drill is not a certified continuity practice.

Do not upload dumps as CI artifacts. Keep dumps out of git (`backups/` is
gitignored). Do not drill SeaweedFS (Compose profile `objects` stays off).

## Dump

```bash
mkdir -p backups
pg_dump -Fc -h 127.0.0.1 -U postgres -d itsm -f backups/itsm.dump
```

`task backup` wraps that command. Prefer `docker compose exec postgres pg_dump`
when the host client is older than the lab server (PostgreSQL 18).

## Restore onto a fresh volume (local rebuild)

```bash
docker compose down -v
docker compose up -d postgres
# wait healthy; init.sh recreates roles
pg_restore -h 127.0.0.1 -U postgres -d itsm --clean --if-exists backups/itsm.dump
```

If the dump was taken after `alembic upgrade head` + seed, skip migrate/seed
unless you need to re-apply later revisions.

## Automated second-database drill (CI and `task restore`)

CI and `tests/integration/test_restore_drill.py` dump `itsm` and restore into
`itsm_restore` on the same cluster. They do not `docker compose down -v` and
do not restore onto the live shared volume.

```bash
uv run python tests/ci/restore_drill.py
```

`task restore` wraps that command. After restore, re-run the isolation catalog
and `GET /api/v1/incidents` for tenant-alpha and tenant-beta against
`itsm_restore`. Operational Intelligence tables (`intelligence.*` and
`events.relationships`) are in the same dump. Feature-flag rollback
(`ITSM_OI_ENABLED=0`) stops new OI writes without deleting observations;
see [operational-intelligence.md](operational-intelligence.md).
