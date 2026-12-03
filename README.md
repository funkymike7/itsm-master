# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 8 hardening adds an isolation
catalog, security controls, and a lab restore drill (`pg_dump` / `pg_restore`
into a second database). Live and unmanaged-target execute stay disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-RST-001, Phase 8)

- Automated dump/restore into `itsm_restore` (not the live shared volume)
- After restore: FORCE RLS catalog + `GET /api/v1/incidents` for alpha/beta
- Lab RPO = last successful `pg_dump`; lab RTO = Compose rebuild + restore +
  isolation tests. Production RPO/RTO stay deferred
- Dumps are not CI artifacts; SeaweedFS is not drilled
- OpenAPI `0.8.0-phase8`; ADR-0020
- Compose profile `obs` / Grafana stays **off**
- `POST /executions` remains the Phase 5 gated lab mock path

Do not pass live hosts to `POST /executions`. Do not enable live execute.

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
`task backup` / `task restore` / `task audit` wrap the runbook commands.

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
