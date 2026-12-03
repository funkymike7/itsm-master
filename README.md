# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 7 adds a major-incident
overlay, IT assets, lab release records, versioned catalog forms, and a
tenant reporting API. Live and unmanaged-target execute stay disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-DSH-001)

- `GET /dashboards/executive` compute-on-read tenant metrics
- `itsm_app` has `USAGE` on `reporting`; snapshot tables FORCE RLS
- Missing domains yield `0`; beta never sees alpha aggregates
- Optional snapshot write materializes the same view (`503` if audit fails)
- OpenAPI `0.7.0-phase7`; Alembic `0029`; ADR-0016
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
