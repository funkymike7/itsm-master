# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 5 adds a versioned fail-closed
remediation policy evaluator on top of the package registry and mock SDK.
Execution connectors stay mocked and disabled.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-POL-001)

- Immutable `approval.policy_revisions` with SHA-256 of canonical JSON
- In-process Python evaluator; default deny; OPA Compose profile stays off
- Missing policy, identity, or audit → 503 RFC 9457 (`policy_unavailable`,
  `identity_unavailable`, `audit_unavailable`)
- R0 lab diagnostics can allow without G8; R1 requires G5/G7/G8 evidence
- `POST /executions` stays 403 `execution_disabled`

Do not add G8 `authorize_execution`, a runner, or real platform connectors from this slice.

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
