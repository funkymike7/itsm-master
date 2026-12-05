# Lab operator handbook

Phase 9 exit for `funkymike7/itsm-master`. Lab package **`0.9.0-phase9`**.
This is a **controlled lab/pilot**, not production activation.
Independent security review is deferred (D93). Production RPO/RTO is
deferred (D94).

Charter: [pilot.md](pilot.md). Gaps: [pilot-gap-catalog.md](../pilot-gap-catalog.md).
Traceability: [traceability.md](../traceability.md). Setup: [setup.md](setup.md).

CI builds lab images with `docker compose build api web` (job `package` on
`.github/workflows/ci.yml`). No registry login or push (D88). Local:
`task package`.

## Start / stop

```bash
cp .env.example .env   # fill local passwords; never commit .env
docker compose up -d postgres
uv sync --frozen --group dev
uv run alembic -c migrations/alembic.ini upgrade head
uv run python -m itsm_api.devseed
docker compose up -d
```

Stop:

```bash
docker compose stop
```

Do not enable Compose profiles `obs`, `objects`, or `connectors` in default
CI. Grafana/Loki/Prometheus **processes** stay off. Valkey is not deployed.

## Probes

Loopback only:

- http://127.0.0.1:8000/health — liveness
- http://127.0.0.1:8000/ready — PostgreSQL migrated and reachable
- http://127.0.0.1:8000/metrics — Prometheus text, **unauthenticated on
  loopback**. Production scrape must use auth (D82). No tenant labels.
- http://127.0.0.1:3100/health — web shell

`GET /metrics` is bound to `127.0.0.1:8000`. It is not Grafana.

## Graceful restart

Compose:

```bash
docker compose stop api
docker compose up -d api
```

Host uvicorn fallback (when the API container cannot reach `postgres`):

```bash
# SIGTERM the existing uvicorn, then:
PYTHONPATH=apps/api/src uv run uvicorn itsm_api.main:app --host 127.0.0.1 --port 8000
```

Do not `DISABLE` RLS as a restart step. Do not pass live hosts to
`POST /executions`.

## Operational Intelligence

Lab OI is documented in [operational-intelligence.md](operational-intelligence.md).
`ITSM_OI_ENABLED` defaults on. Set `0` to stop new OI writes without
deleting observations. Do not enable live execute from that flag.

## Backup / restore

Lab RPO = last successful `pg_dump`. Lab RTO = Compose rebuild + restore +
isolation tests. Details: [backup-restore.md](backup-restore.md).
`task backup` / `task restore`. Do not upload dumps as CI artifacts.

## Rate limits

In-process sliding window (D74). Defaults: `ITSM_RATE_LIMIT_POST=60` and
`ITSM_RATE_LIMIT_GET=300` per 60s, keyed by tenant and subject. Exceeded →
RFC 9457 `429`. `/health`, `/ready`, `/metrics` are exempt. No Valkey.

## Webhook HMAC

`POST /events/webhook` requires `ITSM_EVENT_HMAC_SECRET` (HMAC-SHA256 over
`timestamp.nonce.tenant_id.raw_body`). Missing secret → `503`. Tenant is in
the signed material. Never commit a real value; `.env.example` stays empty.

## Who may enable `ITSM_LIVE_*`

Only Michael Funke or a designated lab operator on this workstation, and
only for **inventory live-read** skip flags (`ITSM_LIVE_WINDOWS`,
`ITSM_LIVE_LINUX`, `ITSM_LIVE_K8S`, `ITSM_LIVE_CLOUD`, `ITSM_LIVE_IBMI`).
Default CI never sets them. Enabling a live-read flag is **not** execution
authorization and does **not** allow live or unmanaged-target execute.
IBM i stays uncertified.

## Lab incident response

If tenant isolation or execute-safety is suspected:

1. Stop write traffic (`docker compose stop api`).
2. Capture `audit.events` as `itsm_migrator` (BYPASSRLS). Keep dumps out of git.
3. File a safety report via `.github/ISSUE_TEMPLATE/safety.yml` (synthetic
   tenants only; no secrets or customer records).
4. Do **not** “fix” by `DISABLE` RLS, `FORCE ROW LEVEL SECURITY` off, or
   enabling live / unmanaged-target execute.
5. Do **not** pass a live host to `POST /executions`.

## What this is not

Not ITIL certification. Not IBM i certification. Not production security
review. Not model correctness. Not a commercial SKU. Not Phase 10.
