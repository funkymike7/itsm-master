# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 8 starts with a tenant
isolation catalog: FORCE RLS on every tenant-owned table including
embeddings, plus cache/queue/object-store inventory. Live and
unmanaged-target execute stay disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-ISO-001, Phase 8 start)

- Catalog ENABLE + FORCE RLS on every table with `tenant_id`
- Includes `knowledge.embeddings`, AI invocations, executions, approvals,
  reporting, outbox/inbox, and audit
- Cache keys reserved as `tenant:{id}:…`; Valkey is **not** deployed
- Object keys reserved as `tenant/{id}/…` (ADR-0006); SeaweedFS stays off
- RabbitMQ routing key `itsm.{tenant_id}.{event_type}`; writers set GUC
- OpenAPI `0.8.0-phase8`; Alembic `0030`; ADR-0018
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
