"""Agent schedules and runs: lease, retry, cancel, coalesce, budgets."""

from __future__ import annotations

import json
import random
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from itsm_api.modules.audit.service import record_event
from itsm_api.modules.intelligence.common import (
    IntelligenceValidationError,
    actor_id,
    dump_row,
    iso,
    next_display,
    utcnow,
)
from itsm_api.modules.intelligence.flags import require_oi_enabled
from itsm_api.modules.intelligence.types import ACTIVE_RUN_STATUSES, JOB_TYPES
from itsm_api.tenancy import set_tenant_guc

JobHandler = Callable[[Connection, dict[str, Any], dict[str, Any]], dict[str, Any]]

DEFAULT_CRON = {
    "unknown_event_analysis": "*/30 * * * *",
    "unknown_event_clustering": "0 * * * *",
    "missed_relationship_discovery": "*/5 * * * *",
    "rca_reevaluation": "*/15 * * * *",
    "historical_relationship_patterns": "0 * * * *",
    "cmdb_dependency_reevaluation": "0 * * * *",
    "vendor_documentation": "0 2 * * *",
    "relationship_definition_discovery": "0 3 * * *",
    "false_match_analysis": "0 4 * * *",
    "remediation_outcome_analysis": "0 5 * * *",
    "definition_expansion_calibration": "0 6 * * 0",
    "incident_resolution_learning": "0 * * * *",
}


def retry_delay_seconds(attempt: int, *, jitter: float | None = None) -> int:
    base = min(300, 2 ** max(attempt, 1))
    noise = random.random() if jitter is None else jitter
    return int(base + noise * base)


def _row(connection: Connection, sql: str, params: dict[str, Any]) -> dict[str, Any] | None:
    found = connection.execute(text(sql), params).mappings().fetchone()
    return dump_row(found) if found else None


def _rows(connection: Connection, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    return [dump_row(item) for item in connection.execute(text(sql), params).mappings()]


def create_schedule(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    job_type = str(body.get("job_type") or "").strip()
    if job_type not in JOB_TYPES:
        raise IntelligenceValidationError("unknown job_type", code="invalid_job_type")
    cron_utc = str(body.get("cron_utc") or DEFAULT_CRON[job_type]).strip()
    if not cron_utc:
        raise IntelligenceValidationError("cron_utc is required")
    actor_uuid = actor_id(connection, actor)
    stamp = utcnow(now)
    schedule_id = uuid4()
    display_id = next_display(connection, tenant_id, "schedule")
    enabled = bool(body.get("enabled", True))
    timeout_seconds = int(
        60 if body.get("timeout_seconds") is None else body["timeout_seconds"]
    )
    max_attempts = int(3 if body.get("max_attempts") is None else body["max_attempts"])
    lease_seconds = int(30 if body.get("lease_seconds") is None else body["lease_seconds"])
    budget_units = int(20 if body.get("budget_units") is None else body["budget_units"])
    next_run_at = body.get("next_run_at") or stamp
    connection.execute(
        text(
            """
            INSERT INTO intelligence.agent_schedules (
                id, tenant_id, display_id, job_type, cron_utc, enabled,
                next_run_at, last_run_at, timeout_seconds, max_attempts,
                lease_seconds, budget_units, budget_used, coalesce_key,
                created_at, created_by, updated_at, updated_by
            ) VALUES (
                :id, :tenant_id, :display_id, :job_type, :cron_utc, :enabled,
                :next_run_at, NULL, :timeout_seconds, :max_attempts,
                :lease_seconds, :budget_units, 0, :coalesce_key,
                :created_at, :created_by, :updated_at, :updated_by
            )
            """
        ),
        {
            "id": schedule_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "job_type": job_type,
            "cron_utc": cron_utc,
            "enabled": enabled,
            "next_run_at": next_run_at,
            "timeout_seconds": timeout_seconds,
            "max_attempts": max_attempts,
            "lease_seconds": lease_seconds,
            "budget_units": budget_units,
            "coalesce_key": body.get("coalesce_key") or job_type,
            "created_at": stamp,
            "created_by": actor_uuid,
            "updated_at": stamp,
            "updated_by": actor_uuid,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.schedule_created",
        resource_type="agent_schedule",
        resource_id=str(schedule_id),
        created_by=actor_uuid,
    )
    found = get_schedule(connection, tenant_id, schedule_id)
    assert found is not None
    return found


def get_schedule(
    connection: Connection, tenant_id: UUID, schedule_id: UUID
) -> dict[str, Any] | None:
    set_tenant_guc(connection, tenant_id)
    return _row(
        connection,
        """
        SELECT * FROM intelligence.agent_schedules
        WHERE tenant_id = :tenant_id AND id = :id
        """,
        {"tenant_id": tenant_id, "id": schedule_id},
    )


def list_schedules(connection: Connection, tenant_id: UUID) -> list[dict[str, Any]]:
    set_tenant_guc(connection, tenant_id)
    return _rows(
        connection,
        """
        SELECT * FROM intelligence.agent_schedules
        WHERE tenant_id = :tenant_id
        ORDER BY display_id ASC
        """,
        {"tenant_id": tenant_id},
    )


def get_run(connection: Connection, tenant_id: UUID, run_id: UUID) -> dict[str, Any] | None:
    set_tenant_guc(connection, tenant_id)
    return _row(
        connection,
        """
        SELECT * FROM intelligence.agent_runs
        WHERE tenant_id = :tenant_id AND id = :id
        """,
        {"tenant_id": tenant_id, "id": run_id},
    )


def list_runs(
    connection: Connection, tenant_id: UUID, *, schedule_id: UUID | None = None
) -> list[dict[str, Any]]:
    set_tenant_guc(connection, tenant_id)
    if schedule_id is None:
        return _rows(
            connection,
            """
            SELECT * FROM intelligence.agent_runs
            WHERE tenant_id = :tenant_id
            ORDER BY created_at DESC, display_id DESC
            LIMIT 100
            """,
            {"tenant_id": tenant_id},
        )
    return _rows(
        connection,
        """
        SELECT * FROM intelligence.agent_runs
        WHERE tenant_id = :tenant_id AND schedule_id = :schedule_id
        ORDER BY created_at DESC, display_id DESC
        LIMIT 100
        """,
        {"tenant_id": tenant_id, "schedule_id": schedule_id},
    )


def _active_run(
    connection: Connection, tenant_id: UUID, schedule_id: UUID
) -> dict[str, Any] | None:
    return _row(
        connection,
        """
        SELECT * FROM intelligence.agent_runs
        WHERE tenant_id = :tenant_id AND schedule_id = :schedule_id
          AND status IN ('PENDING', 'LEASED', 'RUNNING')
        ORDER BY created_at DESC
        LIMIT 1
        """,
        {"tenant_id": tenant_id, "schedule_id": schedule_id},
    )


def enqueue_run(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    schedule_id: UUID,
    now: datetime | None = None,
    coalesce: bool = True,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    schedule = get_schedule(connection, tenant_id, schedule_id)
    if schedule is None:
        raise IntelligenceValidationError("schedule not found", code="not_found")
    stamp = utcnow(now)
    if coalesce:
        existing = _active_run(connection, tenant_id, schedule_id)
        if existing is not None:
            return existing
    if int(schedule["budget_used"]) >= int(schedule["budget_units"]):
        return _insert_run(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            schedule=schedule,
            status="BUDGET_EXHAUSTED",
            now=stamp,
            error_code="budget_exhausted",
            error_detail="schedule budget units are exhausted",
        )
    return _insert_run(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        schedule=schedule,
        status="PENDING",
        now=stamp,
    )


def _insert_run(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    schedule: dict[str, Any],
    status: str,
    now: datetime,
    error_code: str | None = None,
    error_detail: str | None = None,
) -> dict[str, Any]:
    actor_uuid = actor_id(connection, actor)
    run_id = uuid4()
    display_id = next_display(connection, tenant_id, "run")
    try:
        connection.execute(
            text(
                """
                INSERT INTO intelligence.agent_runs (
                    id, tenant_id, display_id, schedule_id, status, attempt,
                    checkpoint, result, error_code, error_detail,
                    budget_consumed, created_at, created_by
                ) VALUES (
                    :id, :tenant_id, :display_id, :schedule_id, :status, 0,
                    '{}'::jsonb, '{}'::jsonb, :error_code, :error_detail,
                    0, :created_at, :created_by
                )
                """
            ),
            {
                "id": run_id,
                "tenant_id": tenant_id,
                "display_id": display_id,
                "schedule_id": schedule["id"],
                "status": status,
                "error_code": error_code,
                "error_detail": error_detail,
                "created_at": now,
                "created_by": actor_uuid,
            },
        )
    except IntegrityError:
        existing = _active_run(connection, tenant_id, UUID(str(schedule["id"])))
        if existing is not None:
            return existing
        raise
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.run_enqueued",
        resource_type="agent_run",
        resource_id=str(run_id),
        created_by=actor_uuid,
        summary=status,
    )
    found = get_run(connection, tenant_id, run_id)
    assert found is not None
    return found


def recover_expired_leases(
    connection: Connection,
    tenant_id: UUID,
    *,
    now: datetime | None = None,
) -> int:
    """Restart-safe reclaim of expired leases. Does not duplicate active runs."""
    set_tenant_guc(connection, tenant_id)
    stamp = utcnow(now)
    result = connection.execute(
        text(
            """
            UPDATE intelligence.agent_runs
            SET status = 'PENDING',
                lease_owner = NULL,
                lease_expires_at = NULL,
                error_code = 'lease_expired',
                error_detail = 'lease expired; recovered on restart or tick'
            WHERE tenant_id = :tenant_id
              AND status IN ('LEASED', 'RUNNING')
              AND lease_expires_at IS NOT NULL
              AND lease_expires_at < :now
              AND cancelled_at IS NULL
            """
        ),
        {"tenant_id": tenant_id, "now": stamp},
    )
    return result.rowcount or 0


def cancel_run(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    run_id: UUID,
    now: datetime | None = None,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    run = get_run(connection, tenant_id, run_id)
    if run is None:
        raise IntelligenceValidationError("run not found", code="not_found")
    if run["status"] not in ACTIVE_RUN_STATUSES:
        raise IntelligenceValidationError("run is not active", code="run_not_active")
    stamp = utcnow(now)
    actor_uuid = actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE intelligence.agent_runs
            SET status = 'CANCELLED',
                cancelled_at = :now,
                cancelled_by = :actor_id,
                finished_at = :now,
                lease_owner = NULL,
                lease_expires_at = NULL
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": run_id, "now": stamp, "actor_id": actor_uuid},
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.run_cancelled",
        resource_type="agent_run",
        resource_id=str(run_id),
        created_by=actor_uuid,
    )
    found = get_run(connection, tenant_id, run_id)
    assert found is not None
    return found


def claim_run(
    connection: Connection,
    *,
    tenant_id: UUID,
    worker: str,
    run_id: UUID,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    set_tenant_guc(connection, tenant_id)
    stamp = utcnow(now)
    run = get_run(connection, tenant_id, run_id)
    if run is None:
        return None
    schedule = get_schedule(connection, tenant_id, UUID(str(run["schedule_id"])))
    if schedule is None:
        return None
    lease_until = stamp + timedelta(seconds=int(schedule["lease_seconds"]))
    result = connection.execute(
        text(
            """
            UPDATE intelligence.agent_runs
            SET status = 'LEASED',
                attempt = attempt + 1,
                lease_owner = :worker,
                lease_expires_at = :lease_until,
                heartbeat_at = :now,
                started_at = COALESCE(started_at, :now)
            WHERE tenant_id = :tenant_id
              AND id = :id
              AND cancelled_at IS NULL
              AND (
                    status = 'PENDING'
                 OR (status IN ('LEASED', 'RUNNING') AND lease_expires_at < :now)
              )
            RETURNING id
            """
        ),
        {
            "tenant_id": tenant_id,
            "id": run_id,
            "worker": worker,
            "lease_until": lease_until,
            "now": stamp,
        },
    )
    if result.fetchone() is None:
        return None
    return get_run(connection, tenant_id, run_id)


def heartbeat_run(
    connection: Connection,
    *,
    tenant_id: UUID,
    run_id: UUID,
    now: datetime | None = None,
    checkpoint: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    set_tenant_guc(connection, tenant_id)
    run = get_run(connection, tenant_id, run_id)
    if run is None or run["status"] not in {"LEASED", "RUNNING"}:
        return None
    if run.get("cancelled_at"):
        return run
    schedule = get_schedule(connection, tenant_id, UUID(str(run["schedule_id"])))
    assert schedule is not None
    stamp = utcnow(now)
    lease_until = stamp + timedelta(seconds=int(schedule["lease_seconds"]))
    connection.execute(
        text(
            """
            UPDATE intelligence.agent_runs
            SET status = 'RUNNING',
                heartbeat_at = :now,
                lease_expires_at = :lease_until,
                checkpoint = CAST(:checkpoint AS jsonb)
            WHERE tenant_id = :tenant_id AND id = :id AND cancelled_at IS NULL
            """
        ),
        {
            "tenant_id": tenant_id,
            "id": run_id,
            "now": stamp,
            "lease_until": lease_until,
            "checkpoint": json.dumps(checkpoint or run.get("checkpoint") or {}),
        },
    )
    return get_run(connection, tenant_id, run_id)


def _finish_run(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    run: dict[str, Any],
    schedule: dict[str, Any],
    status: str,
    result: dict[str, Any],
    error_code: str | None,
    error_detail: str | None,
    now: datetime,
    consume_budget: bool,
) -> dict[str, Any]:
    actor_uuid = actor_id(connection, actor)
    budget = 1 if consume_budget else 0
    connection.execute(
        text(
            """
            UPDATE intelligence.agent_runs
            SET status = :status,
                finished_at = :now,
                result = CAST(:result AS jsonb),
                error_code = :error_code,
                error_detail = :error_detail,
                budget_consumed = :budget,
                lease_owner = NULL,
                lease_expires_at = NULL
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "tenant_id": tenant_id,
            "id": run["id"],
            "status": status,
            "now": now,
            "result": json.dumps(result),
            "error_code": error_code,
            "error_detail": error_detail,
            "budget": budget,
        },
    )
    if consume_budget:
        connection.execute(
            text(
                """
                UPDATE intelligence.agent_schedules
                SET budget_used = budget_used + :budget,
                    last_run_at = :now,
                    updated_at = :now
                WHERE tenant_id = :tenant_id AND id = :schedule_id
                """
            ),
            {
                "tenant_id": tenant_id,
                "schedule_id": schedule["id"],
                "budget": budget,
                "now": now,
            },
        )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.run_finished",
        resource_type="agent_run",
        resource_id=str(run["id"]),
        created_by=actor_uuid,
        summary=status,
    )
    found = get_run(connection, tenant_id, UUID(str(run["id"])))
    assert found is not None
    return found


def fail_or_retry(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    run_id: UUID,
    error_code: str,
    error_detail: str,
    now: datetime | None = None,
    jitter: float = 0.0,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    run = get_run(connection, tenant_id, run_id)
    if run is None:
        raise IntelligenceValidationError("run not found", code="not_found")
    schedule = get_schedule(connection, tenant_id, UUID(str(run["schedule_id"])))
    assert schedule is not None
    stamp = utcnow(now)
    attempt = int(run["attempt"])
    max_attempts = int(schedule["max_attempts"])
    if attempt < max_attempts:
        delay = retry_delay_seconds(attempt, jitter=jitter)
        retry_at = stamp + timedelta(seconds=delay)
        connection.execute(
            text(
                """
                UPDATE intelligence.agent_runs
                SET status = 'PENDING',
                    next_retry_at = :retry_at,
                    error_code = :error_code,
                    error_detail = :error_detail,
                    lease_owner = NULL,
                    lease_expires_at = NULL
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": run_id,
                "retry_at": retry_at,
                "error_code": error_code,
                "error_detail": error_detail,
            },
        )
        found = get_run(connection, tenant_id, run_id)
        assert found is not None
        return found
    return _finish_run(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        run=run,
        schedule=schedule,
        status="DEAD_LETTER",
        result={"retries_exhausted": True},
        error_code=error_code,
        error_detail=error_detail,
        now=stamp,
        consume_budget=True,
    )


def execute_run(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    run_id: UUID,
    worker: str = "lab-worker",
    handler: JobHandler | None = None,
    now: datetime | None = None,
    jitter: float = 0.0,
) -> dict[str, Any]:
    require_oi_enabled()
    set_tenant_guc(connection, tenant_id)
    stamp = utcnow(now)
    claimed = claim_run(
        connection, tenant_id=tenant_id, worker=worker, run_id=run_id, now=stamp
    )
    if claimed is None:
        current = get_run(connection, tenant_id, run_id)
        if current is None:
            raise IntelligenceValidationError("run not found", code="not_found")
        return current
    if claimed.get("cancelled_at") or claimed["status"] == "CANCELLED":
        return claimed
    schedule = get_schedule(connection, tenant_id, UUID(str(claimed["schedule_id"])))
    assert schedule is not None
    if int(schedule["budget_used"]) >= int(schedule["budget_units"]):
        return _finish_run(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            run=claimed,
            schedule=schedule,
            status="BUDGET_EXHAUSTED",
            result={},
            error_code="budget_exhausted",
            error_detail="schedule budget units are exhausted",
            now=stamp,
            consume_budget=False,
        )
    heartbeat_run(connection, tenant_id=tenant_id, run_id=run_id, now=stamp)
    refreshed = get_run(connection, tenant_id, run_id)
    assert refreshed is not None
    if refreshed.get("cancelled_at"):
        return cancel_run(
            connection, tenant_id=tenant_id, actor=actor, run_id=run_id, now=stamp
        )
    job = handler
    if job is None:
        from itsm_api.modules.intelligence.jobs import handler_for

        job = handler_for(str(schedule["job_type"]))
    try:
        result = job(connection, schedule, refreshed)
    except IntelligenceValidationError as exc:
        return fail_or_retry(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            run_id=run_id,
            error_code=exc.code,
            error_detail=str(exc),
            now=stamp,
            jitter=jitter,
        )
    except Exception as exc:  # noqa: BLE001 — job failure becomes retry/dead-letter
        return fail_or_retry(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            run_id=run_id,
            error_code="job_failed",
            error_detail=str(exc),
            now=stamp,
            jitter=jitter,
        )
    return _finish_run(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        run=refreshed,
        schedule=schedule,
        status="SUCCEEDED",
        result=result,
        error_code=None,
        error_detail=None,
        now=stamp,
        consume_budget=True,
    )


def tick_due_schedules(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    now: datetime | None = None,
    execute: bool = True,
    worker: str = "lab-worker",
) -> list[dict[str, Any]]:
    """Recover expired leases, enqueue due work, optionally execute."""
    require_oi_enabled()
    set_tenant_guc(connection, tenant_id)
    stamp = utcnow(now)
    recover_expired_leases(connection, tenant_id, now=stamp)
    due = _rows(
        connection,
        """
        SELECT * FROM intelligence.agent_schedules
        WHERE tenant_id = :tenant_id
          AND enabled = true
          AND next_run_at IS NOT NULL
          AND next_run_at <= :now
        ORDER BY next_run_at ASC, display_id ASC
        """,
        {"tenant_id": tenant_id, "now": stamp},
    )
    finished: list[dict[str, Any]] = []
    for schedule in due:
        run = enqueue_run(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            schedule_id=UUID(str(schedule["id"])),
            now=stamp,
            coalesce=True,
        )
        if execute and run["status"] in ACTIVE_RUN_STATUSES:
            if run["status"] == "PENDING" and run.get("next_retry_at"):
                retry_at = run["next_retry_at"]
                if isinstance(retry_at, str):
                    retry_at = datetime.fromisoformat(retry_at)
                if retry_at.tzinfo is None:
                    from datetime import UTC

                    retry_at = retry_at.replace(tzinfo=UTC)
                if retry_at > stamp:
                    finished.append(run)
                    continue
            run = execute_run(
                connection,
                tenant_id=tenant_id,
                actor=actor,
                run_id=UUID(str(run["id"])),
                worker=worker,
                now=stamp,
            )
        connection.execute(
            text(
                """
                UPDATE intelligence.agent_schedules
                SET next_run_at = :next_run_at, updated_at = :now
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": schedule["id"],
                "next_run_at": stamp + timedelta(hours=1),
                "now": stamp,
            },
        )
        finished.append(run)
    return finished


def schedule_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "display_id": row["display_id"],
        "job_type": row["job_type"],
        "cron_utc": row["cron_utc"],
        "enabled": row["enabled"],
        "next_run_at": iso(row.get("next_run_at")),
        "last_run_at": iso(row.get("last_run_at")),
        "timeout_seconds": row["timeout_seconds"],
        "max_attempts": row["max_attempts"],
        "lease_seconds": row["lease_seconds"],
        "budget_units": row["budget_units"],
        "budget_used": row["budget_used"],
    }


def run_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "display_id": row["display_id"],
        "schedule_id": row["schedule_id"],
        "status": row["status"],
        "attempt": row["attempt"],
        "lease_owner": row.get("lease_owner"),
        "lease_expires_at": iso(row.get("lease_expires_at")),
        "heartbeat_at": iso(row.get("heartbeat_at")),
        "started_at": iso(row.get("started_at")),
        "finished_at": iso(row.get("finished_at")),
        "next_retry_at": iso(row.get("next_retry_at")),
        "error_code": row.get("error_code"),
        "error_detail": row.get("error_detail"),
        "cancelled_at": iso(row.get("cancelled_at")),
        "result": row.get("result") or {},
        "checkpoint": row.get("checkpoint") or {},
    }
