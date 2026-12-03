# Lab backup and restore (FOUND-001)

RPO/RTO for production are still open (D10). Lab practice:

```bash
mkdir -p backups
pg_dump -Fc -h 127.0.0.1 -U postgres -d itsm > backups/itsm.dump
```

Restore onto a fresh volume:

```bash
docker compose down -v
docker compose up -d postgres
# wait healthy; init.sh recreates roles
pg_restore -h 127.0.0.1 -U postgres -d itsm --clean --if-exists backups/itsm.dump
```

Acceptance: after restore, re-run `tests/integration/test_tenant_isolation.py`. Keep dumps out of git (`backups/` is gitignored).
