# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 7 adds a major-incident
overlay, IT assets, lab release records, versioned catalog forms, a tenant
reporting API, and a continual-improvement register. Live and
unmanaged-target execute stay disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-IMP-001, Phase 7 exit)

- `reporting.improvements` register (`identified` … `cancelled`)
- Benefits are numeric value + unit text; not spec §18 ROI
- Optional links to incident, PIR, problem, change, release
- `GET /dashboards/executive` includes `improvement_open_count`
- OpenAPI `0.7.0-phase7`; Alembic `0030`; ADR-0017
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
