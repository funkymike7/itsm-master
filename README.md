# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 1 is foundation only: identity,
tenant isolation, API/UI skeletons, broker/outbox, audit, and CI. Execution
connectors stay mocked and disabled for state changes.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-FOUND-007, Phase 1 exit)

- Lab seed + [reset](docs/runbooks/reset.md) (`task reset` / Compose `down -v`)
- CI path-scope vs `tasks/ITSM-*.yaml`; fixture rejects `policies/`
- `pip-audit` and `pnpm audit` in CI; findings triaged in
  [docs/runbooks/dependency-audit.md](docs/runbooks/dependency-audit.md)
- SBOM stub: `.github/sbom/itsm-master.cdx.json` (Apache-2.0)
- Prior slices: Postgres RLS, Keycloak `/me`, OpenAPI 3.1 / RFC 9457, Next.js
  shell, append-only audit, outbox + RabbitMQ heartbeat, `POST /executions` 403

Do not start Phase 2 domains (incidents, problems, changes, requests, CMDB, AI,
real connectors).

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
