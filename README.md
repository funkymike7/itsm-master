# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 6 exit is gated R0 live-read
on authorized lab inventory. Live and unmanaged-target execute stay disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-CON-002)

- Gated R0 live-read against listed inventory hosts (`labels.host` only)
- Fake transport in CI (no sockets, no cloud SDKs, no host Docker socket)
- Unlisted targets `403 target_not_allowed`; missing credential refs fail closed
- Azure/GCP/OCI live-read stay `capability_unsupported`
- IBM i live tests skip with `ibm_i_access_unavailable` and are not certification
- Compose profile `connectors` stays **off** in default CI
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
