"""Compute-on-read executive metrics. Tenant from GUC. Missing counts are 0."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import ProgrammingError

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.dashboards.types import (
    DENOMINATORS,
    IMPROVEMENT_OPEN_STATES,
    MAJOR_ACTIVE_STATUSES,
    OPEN_INCIDENT_STATES_EXCLUDED,
    PRIORITIES,
    REQUEST_BACKLOG_STATES_EXCLUDED,
    SNAPSHOT_RECORDED,
    AuditUnavailableError,
    IdentityUnavailableError,
)
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue

_SELECT = """
    SELECT id, tenant_id, display_id, metrics, generated_at, created_at, record_version
    FROM reporting.dashboard_snapshots
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _require_actor(actor: str) -> None:
    if not (actor or "").strip():
        raise IdentityUnavailableError("identity context is missing")


def _audit_or_unavailable(**kwargs: Any) -> None:
    try:
        record_event(**kwargs)
    except (AuditWriteError, OutboxWriteError) as exc:
        raise AuditUnavailableError("audit insert failed") from exc


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _load(value: Any) -> Any:
    if value is None:
        return {}
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


def _scalar(connection: Connection, sql: str, params: dict[str, Any], default: int = 0) -> int:
    try:
        with connection.begin_nested():
            row = connection.execute(text(sql), params).fetchone()
    except ProgrammingError:
        return default
    if row is None or row[0] is None:
        return default
    return int(row[0])


def compute_executive(connection: Connection, tenant_id: UUID) -> dict[str, Any]:
    params = {"tenant_id": tenant_id}
    excluded = ", ".join(f"'{state}'" for state in OPEN_INCIDENT_STATES_EXCLUDED)
    by_priority = {key: 0 for key in PRIORITIES}
    try:
        with connection.begin_nested():
            rows = connection.execute(
                text(
                    f"""
                    SELECT priority, COUNT(*)
                    FROM incident.incidents
                    WHERE tenant_id = :tenant_id
                      AND state NOT IN ({excluded})
                    GROUP BY priority
                    """
                ),
                params,
            ).fetchall()
        for priority, count in rows:
            if priority in by_priority:
                by_priority[str(priority)] = int(count)
    except ProgrammingError:
        pass

    paused = _scalar(
        connection,
        """
        SELECT COUNT(*) FROM sla.timers
        WHERE tenant_id = :tenant_id AND status = 'paused'
        """,
        params,
    )
    breaches = _scalar(
        connection,
        "SELECT COUNT(*) FROM sla.breaches WHERE tenant_id = :tenant_id",
        params,
    )
    major_status = ", ".join(f"'{item}'" for item in MAJOR_ACTIVE_STATUSES)
    major = _scalar(
        connection,
        f"""
        SELECT COUNT(*) FROM incident.major_incidents
        WHERE tenant_id = :tenant_id AND status IN ({major_status})
        """,
        params,
    )
    failed = _scalar(
        connection,
        """
        SELECT COUNT(*) FROM change.changes
        WHERE tenant_id = :tenant_id AND state = 'failed'
        """,
        params,
    )
    request_excluded = ", ".join(f"'{state}'" for state in REQUEST_BACKLOG_STATES_EXCLUDED)
    backlog_count = _scalar(
        connection,
        f"""
        SELECT COUNT(*) FROM request.requests
        WHERE tenant_id = :tenant_id AND state NOT IN ({request_excluded})
        """,
        params,
    )
    oldest = _scalar(
        connection,
        f"""
        SELECT COALESCE(EXTRACT(EPOCH FROM (now() - MIN(created_at)))::bigint, 0)
        FROM request.requests
        WHERE tenant_id = :tenant_id AND state NOT IN ({request_excluded})
        """,
        params,
    )
    assets = _scalar(
        connection,
        """
        SELECT COUNT(*) FROM cmdb.assets
        WHERE tenant_id = :tenant_id AND lifecycle = 'in_use'
        """,
        params,
    )
    releases = _scalar(
        connection,
        """
        SELECT COUNT(*) FROM change.releases
        WHERE tenant_id = :tenant_id AND state = 'in_progress'
        """,
        params,
    )
    open_imp = ", ".join(f"'{item}'" for item in IMPROVEMENT_OPEN_STATES)
    improvements = _scalar(
        connection,
        f"""
        SELECT COUNT(*) FROM reporting.improvements
        WHERE tenant_id = :tenant_id AND state IN ({open_imp})
        """,
        params,
    )
    metrics = {
        "open_incidents_by_priority": by_priority,
        "sla_paused_count": paused,
        "sla_breach_count": breaches,
        "major_incident_active_count": major,
        "change_failure_recorded_count": failed,
        "request_backlog_count": backlog_count,
        "request_backlog_oldest_age_seconds": oldest,
        "asset_in_use_count": assets,
        "release_in_progress_count": releases,
        "improvement_open_count": improvements,
    }
    return {
        "id": "executive",
        "tenant_id": str(tenant_id),
        "generated_at": datetime.now(UTC).isoformat(),
        "source": "compute_on_read",
        "metrics": metrics,
        "denominators": dict(DENOMINATORS),
    }


def snapshot_payload(row: Any) -> dict[str, Any]:
    metrics = _load(row.metrics)
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "generated_at": _iso(row.generated_at),
        "source": "snapshot",
        "metrics": metrics.get("metrics", metrics),
        "denominators": metrics.get("denominators", dict(DENOMINATORS)),
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
    }


def find_snapshot_idempotency(connection: Connection, tenant_id: UUID, key: str) -> UUID | None:
    row = connection.execute(
        text(
            """
            SELECT resource_id FROM reporting.dashboard_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    return None if row is None else row.resource_id


def get_snapshot(
    connection: Connection, tenant_id: UUID, snapshot_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": snapshot_id},
    ).fetchone()
    if row is None:
        return None
    return snapshot_payload(row)


def list_snapshots(
    connection: Connection,
    tenant_id: UUID,
    *,
    after: UUID | None,
    limit: int,
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def _next_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO reporting.dashboard_snapshot_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = reporting.dashboard_snapshot_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"SNAP-{int(row.last_value):07d}"


def create_snapshot(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    computed = compute_executive(connection, tenant_id)
    actor_id = _actor_id(connection, actor)
    snapshot_id = uuid4()
    display = _next_id(connection, tenant_id)
    stored = {
        "metrics": computed["metrics"],
        "denominators": computed["denominators"],
    }
    connection.execute(
        text(
            """
            INSERT INTO reporting.dashboard_snapshots (
                id, tenant_id, display_id, metrics, generated_at,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, CAST(:metrics AS jsonb), now(),
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": snapshot_id,
            "tenant_id": tenant_id,
            "display_id": display,
            "metrics": json.dumps(stored, sort_keys=True, separators=(",", ":")),
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO reporting.dashboard_idempotency_keys (
                    tenant_id, key, resource_id, created_at
                )
                VALUES (:tenant_id, :key, :resource_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "resource_id": snapshot_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="dashboard.snapshot_recorded",
        resource_type="reporting.dashboard_snapshots",
        resource_id=str(snapshot_id),
        correlation_id=correlation_id,
        summary=f"{display} executive compute-on-read snapshot",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=SNAPSHOT_RECORDED,
            aggregate_id=snapshot_id,
            correlation_id=correlation_id,
            payload={"display_id": display, "source": "compute_on_read"},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_snapshot(connection, tenant_id, snapshot_id)
    assert loaded is not None
    return loaded
