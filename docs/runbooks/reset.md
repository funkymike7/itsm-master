# Lab reset (FOUND-001)

Destroys the Compose volume and reseeds synthetic tenants.

```bash
docker compose down -v
docker compose up -d postgres
# wait until healthy
uv run alembic -c migrations/alembic.ini upgrade head
uv run python -m itsm_api.devseed
docker compose up -d api
```

Re-run isolation tests after reset:

```bash
uv run pytest tests/integration/test_tenant_isolation.py -q
```
