# Operational Intelligence lab runbook

ITSM-OI-008 / ADR-0055. Lab package **`0.9.0-phase9`**. This is a
**controlled lab**, not production activation and not Phase 10.

Execute stays mocked. The mock LLM stays in-process. There is no GPU.
IBM i labels in the unix catalog are not certified. Distinctive ITSM
Master ink-navy chrome only. Grafana/`obs` stays off.

Related: [operations.md](operations.md), [backup-restore.md](backup-restore.md),
[setup.md](setup.md).

## Feature flag

`ITSM_OI_ENABLED` defaults **on** when unset or empty so ingest and
existing OI writes keep working.

Rollback (stops new OI writes; does **not** delete observations):

```bash
# in .env or the API process environment
ITSM_OI_ENABLED=0
# restart the API
docker compose stop api
docker compose up -d api
```

With the flag off:

- `POST /events` still accepts observations
- identify, agent tick/execute, and remediation evaluate/execute refuse
- lab `/intelligence/*` and `/agents/*` writes return `503 oi_disabled`
- stored assessments, definitions, and `events.raw` remain

Re-enable by unsetting the variable or setting `ITSM_OI_ENABLED=1`, then
restart the API. Do not `DISABLE` RLS as a rollback step. Do not enable
live or unmanaged-target execute.

## Isolation

Tenant comes from the verified JWT GUC, never the body. FORCE RLS on
`intelligence.*` and `events.relationships`. Empty GUC hides rows.

Lab HTTP permission matrix (spec §14 roles):

| Action | Allowed roles |
| --- | --- |
| read | engineer, noc_operator, auditor, tenant_admin, knowledge_author, independent_reviewer, policy_admin, remediation_approver |
| write | engineer, policy_admin, tenant_admin, knowledge_author |
| approve | independent_reviewer, tenant_admin, remediation_approver |
| execute (mocked only) | remediation_approver, tenant_admin |
| export | auditor, tenant_admin, engineer |

`integration_writer` may ingest events and cannot read OI collections.

## Backup / restore

`intelligence.*` and `events.relationships` are in the same `pg_dump` as
the rest of `itsm`. Use `task backup` / `task restore` (ADR-0020). After
restore, re-run isolation tests including
`tests/integration/test_oi_hardening_gate.py`. Do not upload dumps as CI
artifacts. SeaweedFS / profile `objects` is not drilled.

## Lab load (local only)

Spec §14 provisional targets (100 observations/sec for 15 minutes, burst
500/sec, p95 durable receipt under 500 ms) are **not** CI gates and are
**not** production SLOs.

Local procedure, synthetic JWTs, mock execute only:

```bash
uv run pytest -q tests/integration/test_oi_hardening_gate.py tests/performance
```

Do not add a GPU. Do not run a 15-minute soak in GitHub Actions. Measure
on the lab workstation if you need a baseline, then record hardware,
payload mix, and queue lag. Adjust after that baseline; do not treat the
spec numbers as commitments.

## Failure / rollback drill

1. Confirm ingest works (`POST /events`).
2. Set `ITSM_OI_ENABLED=0` and restart the API.
3. Confirm identify / agent tick / remediation evaluate refuse and lab
   OI HTTP writes return `503`.
4. Confirm `events.raw` / `events.normalized` rows from step 1 remain.
5. Restore from the last `pg_dump` into `itsm_restore` if you need a
   second-database proof (`task restore`).
6. Unset the flag and restart to resume OI writes.

## What this is not

Not ITIL certification. Not IBM i certification. Not production security
review. Not model correctness. Not live execute. Not Phase 10.
