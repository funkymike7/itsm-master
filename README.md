# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 5 adds G8 execution
authorization on top of the package registry, mock SDK, and fail-closed policy.
Execution connectors stay mocked and disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-APR-001)

- `POST /approvals` with `authorize_execution` binds artifact SHA-256, parameter
  digest, lab target, reviewer, expiry, policy version, and change id (R1)
- Author cannot approve their own package (`403 self_approval_forbidden`)
- Material change after bind records `approval.invalidated`
- `approve_documentation` does not create a G8 row
- `POST /executions` stays 403 `execution_disabled`

Do not add a runner or real platform connectors from this slice.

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
