# Lab setup

Minimum host sizing is in the governing spec. No GPU flags.

```bash
cp .env.example .env
# fill passwords and URLs; never commit .env
# DATABASE_URL=postgresql+psycopg://itsm_app:<app-password>@127.0.0.1:5432/itsm
# DATABASE_MIGRATOR_URL=postgresql+psycopg://itsm_migrator:<migrator-password>@127.0.0.1:5432/itsm

docker compose up -d postgres
# wait until healthy
uv sync --frozen --group dev
uv run alembic -c migrations/alembic.ini upgrade head
uv run python -m itsm_api.devseed
docker compose up -d
```

`task seed` is the migrate + seed pair. `task reset` is documented in
[reset.md](reset.md).

Probes (loopback only):

- http://127.0.0.1:8000/health — liveness, no dependency checks
- http://127.0.0.1:8000/ready — PostgreSQL must be migrated and reachable
- http://127.0.0.1:8000/metrics — Prometheus text, unauthenticated on loopback.
  Production scrape must use auth (D82).
- http://127.0.0.1:3100/health — Next.js shell (after `web` is up)

Default Compose services: PostgreSQL, Keycloak, RabbitMQ, API, web. Valkey is
not in this compose file. Optional profiles named in ADR-0003 (`objects`,
`obs`, `secrets`, `policy`, `workflows`, `mail`) are not present in the YAML
and stay off.

If the `api` container cannot reach `postgres` on the Compose network (TCP
timeout to `postgres:5432` while host `127.0.0.1:5432` works), run the API on
the host against the published loopback port:

```bash
docker compose up -d postgres
PYTHONPATH=apps/api/src uv run uvicorn itsm_api.main:app --host 127.0.0.1 --port 8000
```

That fallback still binds the probes to loopback. Normal Docker Engine/Desktop
bridge networking does not need it.

Synthetic tenants: `tenant-alpha`, `tenant-beta`. Seed passwords live only in
local `.env`.
