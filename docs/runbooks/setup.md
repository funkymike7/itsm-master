# Lab setup (FOUND-001)

Minimum host sizing is in the governing spec. No GPU flags.

```bash
cp .env.example .env
# set POSTGRES_PASSWORD, ITSM_APP_PASSWORD, ITSM_MIGRATOR_PASSWORD
# DATABASE_URL=postgresql+psycopg://itsm_app:<app-password>@127.0.0.1:5432/itsm
# DATABASE_MIGRATOR_URL=postgresql+psycopg://itsm_migrator:<migrator-password>@127.0.0.1:5432/itsm

docker compose up -d postgres
# wait until healthy
uv sync --frozen --group dev
uv run alembic -c migrations/alembic.ini upgrade head
uv run python -m itsm_api.devseed
docker compose up -d api
```

Probes (loopback only):

- http://127.0.0.1:8000/health — liveness, no dependency checks
- http://127.0.0.1:8000/ready — PostgreSQL must be migrated and reachable

Keycloak, the web app, RabbitMQ, and Valkey are not started in FOUND-001.

If the `api` container cannot reach `postgres` on the Compose network (TCP timeout to `postgres:5432` while host `127.0.0.1:5432` works), run the API on the host against the published loopback port:

```bash
docker compose up -d postgres
PYTHONPATH=apps/api/src uv run uvicorn itsm_api.main:app --host 127.0.0.1 --port 8000
```

That fallback still binds the probes to loopback. Normal Docker Engine/Desktop bridge networking does not need it.

Synthetic tenants: `tenant-alpha`, `tenant-beta`. Seed passwords live only in local `.env`.
