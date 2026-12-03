# Lab reset

Destroys Compose volumes and reseeds synthetic tenants (`tenant-alpha`,
`tenant-beta`). Seed passwords stay in local `.env` only.

Canonical (Docker Compose):

```bash
docker compose down -v
docker compose up -d postgres
# wait until healthy (pg_isready -h 127.0.0.1 -U postgres -d itsm)
uv sync --frozen --group dev
uv run alembic -c migrations/alembic.ini upgrade head
uv run python -m itsm_api.devseed
docker compose up -d
```

If `task` is installed, `task reset` runs the same sequence (see `Taskfile.yml`).

Host fallback (Compose bridge cannot reach `postgres:5432`, or the Docker
socket is unavailable): leave the published loopback Postgres running, then
re-apply migrations and seed against `127.0.0.1:5432`:

```bash
uv run alembic -c migrations/alembic.ini upgrade head
uv run python -m itsm_api.devseed
```

Re-run isolation tests after reset:

```bash
uv run pytest tests/integration/test_tenant_isolation.py -q
```

Optional after a full Compose reset: Keycloak import + `keycloak-bootstrap`,
RabbitMQ, API, and web come up with `docker compose up -d`. The API image
cannot reach Postgres on some lab engines; run it on the host:

```bash
PYTHONPATH=apps/api/src uv run uvicorn itsm_api.main:app --host 127.0.0.1 --port 8000
```
