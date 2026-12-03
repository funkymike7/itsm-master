# ITSM Master

API-first, multi-tenant ITSM/ESM platform. Phase 1 is foundation only: identity,
tenant isolation, API/UI skeletons, broker/outbox, audit, and CI. Execution
connectors stay mocked and disabled for state changes.

This repository is `funkymike7/itsm-master`. First-party code is Apache-2.0.

## Current slice (ITSM-FOUND-001)

- Repository governance: `AGENTS.md`, `CODEOWNERS`, ADRs, task manifest
- Docker Compose on **loopback**: PostgreSQL 18 + pgvector, FastAPI
- Alembic migrations: roles/schemas, tenant + identity projections, **FORCE RLS**
- Two synthetic tenants: `tenant-alpha`, `tenant-beta`
- `GET /health` (liveness) and `GET /ready` (PostgreSQL)
- Cross-tenant denial tests (fail without RLS, pass with RLS)

Not in this slice: Keycloak/`/me`, OpenAPI/RFC 9457 mapper, Next.js, audit
append-only, outbox/RabbitMQ, execution routes, Kubernetes/Helm/Terraform.

## Lab setup

See [docs/runbooks/setup.md](docs/runbooks/setup.md). Short form:

```bash
cp .env.example .env   # fill local passwords; never commit .env
docker compose up -d --build
```

Probes:

- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/ready

Reset: [docs/runbooks/reset.md](docs/runbooks/reset.md).
Backup/restore: [docs/runbooks/backup-restore.md](docs/runbooks/backup-restore.md).

## Tests

```bash
uv sync --frozen --group dev
uv run pytest -q
```

Integration tests need PostgreSQL on `127.0.0.1:5432` (Compose `postgres` or CI service).

## License

Apache License 2.0. See `LICENSE` and `NOTICE`.
