# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 5 adds a gated in-process lab
mock runner on top of the package registry, mock SDK, policy, and G8 approvals.
Live and unmanaged-target execute stay disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-EXE-001)

- `POST /executions` proceeds only when identity, policy, G8, lab fixture, and
  risk R0/R1 gates pass
- Direct `MockAdapter.execute_approved_action` without a coordinator grant stays
  compiled out
- Tamper, expiry, target mismatch, self-execution, R2, and `execute_automatically`
  are denied with specific RFC 9457 codes
- Incident state does not auto-transition on success

Do not add independent validation or real platform connectors from this slice.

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
