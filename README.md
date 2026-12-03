# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 5 starts with an immutable
remediation package registry. Execution connectors stay mocked and disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-REM-001)

- `POST /packages` registers a draft package with spec §9 files and SHA-256
- `POST /packages/{id}/revisions` adds an immutable revision (no in-place rewrite)
- Digest is tenant-scoped; cross-tenant GET is 404
- Seeded R0 lab template: read-only workload status, 120s, rollback not_applicable
- Implementation payload is inert; `POST /executions` stays 403

Do not add the mock SDK, policy evaluator, G8 approvals, or a runner from this slice.

## Lab setup

See [docs/runbooks/setup.md](docs/runbooks/setup.md). Short form:

```bash
cp .env.example .env   # fill local passwords; never commit .env
docker compose up -d postgres
uv sync --frozen --group dev
uv run alembic -c migrations/alembic.ini upgrade head
uv run python -m itsm_api.devseed
docker compose up -d
```

If [Task](https://taskfile.dev) is installed, `task seed` / `task reset` /
`task backup` / `task audit` wrap the runbook commands.

Probes:

- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/ready
- http://127.0.0.1:3000/health (web shell)

Reset: [docs/runbooks/reset.md](docs/runbooks/reset.md).
Backup/restore: [docs/runbooks/backup-restore.md](docs/runbooks/backup-restore.md).

## Tests

```bash
uv sync --frozen --group dev
uv run pytest -q
pnpm install --frozen-lockfile
pnpm web:typecheck
```

Integration tests need PostgreSQL on `127.0.0.1:5432` (Compose `postgres` or CI service).
Playwright smoke stays local (`pnpm web:test`); it is not the default CI gate.

## License

Apache License 2.0. See `LICENSE` and `NOTICE`.
