# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 9 is a controlled lab/pilot
(not production activation) on top of Phase 8 hardening. Live and
unmanaged-target execute stay disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-PKG-001, Phase 9 packaging)

- Lab package version: `0.9.0-phase9` (aligned with OpenAPI; not a commercial SKU)
- Changelog: [CHANGELOG.md](CHANGELOG.md). Phase 9 stays unreleased until OPS-001
- CI builds Compose `api` and `web` images with no registry login or push
- Local: `task package` → `docker compose build api web`
- Charter: `docs/runbooks/pilot.md`. Gaps: `docs/pilot-gap-catalog.md`
- `POST /executions` remains the Phase 5 gated lab mock path (R0/R1)
- Grafana/`obs` off; Valkey not deployed; no Helm
- Do not start OPS. Do not claim ITIL, IBM i, or model correctness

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
`task backup` / `task restore` / `task audit` / `task package` wrap the
runbook and packaging commands.

Probes:

- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/ready
- http://127.0.0.1:8000/metrics (loopback Prometheus text)
- http://127.0.0.1:3000/health (web shell)

Reset: [docs/runbooks/reset.md](docs/runbooks/reset.md).
Backup/restore: [docs/runbooks/backup-restore.md](docs/runbooks/backup-restore.md).

## Tests

```bash
uv sync --frozen --group dev
uv run pytest -q
pnpm install --frozen-lockfile
pnpm web:typecheck
pnpm web:test
```

Integration tests need PostgreSQL on `127.0.0.1:5432` (Compose `postgres` or CI service).
Playwright + axe run unauthenticated in CI (`pnpm web:test`). Live Keycloak
stays skipped unless `ITSM_LIVE_WEB=1`.

## License

Apache License 2.0. See `LICENSE` and `NOTICE`.
