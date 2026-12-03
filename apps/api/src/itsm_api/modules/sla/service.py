"""SLA writes share a transaction with audit and outbox."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.outbox.service import enqueue
from itsm_api.modules.sla.calendar import business_elapsed, due_at_wall
from itsm_api.modules.sla.types import (
    DEFAULT_PAUSE_STATES,
    PRIORITIES,
    SlaValidationError,
)

BREACHED_TYPE = "sla.breached"

_CAL_SELECT = """
    SELECT id, tenant_id, display_id, name, timezone, weekly, holidays,
           created_at, updated_at, record_version
    FROM sla.calendars
"""
_POL_SELECT = """
    SELECT id, tenant_id, display_id, name, service_id, calendar_id,
           current_revision, created_at, updated_at, record_version
    FROM sla.policies
"""
_REV_SELECT = """
    SELECT id, tenant_id, policy_id, revision, targets, pause_rules, escalation,
           created_at, created_by
    FROM sla.policy_revisions
"""
_TMR_SELECT = """
    SELECT id, tenant_id, display_id, incident_id, policy_id, policy_revision_id,
           clock_type, status, target_seconds, elapsed_seconds, running_since,
           due_at, created_at, updated_at, record_version
    FROM sla.timers
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _next_id(connection: Connection, tenant_id: UUID, table: str, prefix: str) -> str:
    row = connection.execute(
        text(
            f"""
            INSERT INTO {table} (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = {table}.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"{prefix}-{int(row.last_value):07d}"


def _dump(value: Any) -> str:
    return json.dumps(value if value is not None else {})


def _load(value: Any) -> Any:
    if value is None:
        return {}
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def calendar_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "name": row.name,
        "timezone": row.timezone,
        "weekly": _load(row.weekly),
        "holidays": _load(row.holidays),
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def revision_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "policy_id": str(row.policy_id),
        "revision": int(row.revision),
        "targets": _load(row.targets),
        "pause_rules": _load(row.pause_rules),
        "escalation": _load(row.escalation),
        "created_at": _iso(row.created_at),
    }


def policy_payload(row: Any, revision: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "name": row.name,
        "service_id": row.service_id,
        "calendar_id": str(row.calendar_id) if row.calendar_id else None,
        "current_revision": int(row.current_revision),
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }
    if revision is not None:
        payload["revision"] = revision
    return payload


def timer_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "incident_id": str(row.incident_id),
        "policy_id": str(row.policy_id),
        "policy_revision_id": str(row.policy_revision_id),
        "clock_type": row.clock_type,
        "status": row.status,
        "target_seconds": int(row.target_seconds),
        "elapsed_seconds": int(row.elapsed_seconds),
        "running_since": _iso(row.running_since),
        "due_at": _iso(row.due_at),
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_calendar(
    connection: Connection, tenant_id: UUID, calendar_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_CAL_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": calendar_id},
    ).fetchone()
    return calendar_payload(row) if row else None


def get_policy(
    connection: Connection, tenant_id: UUID, policy_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_POL_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": policy_id},
    ).fetchone()
    if row is None:
        return None
    rev = _current_revision(connection, tenant_id, policy_id, int(row.current_revision))
    return policy_payload(row, rev)


def list_calendars(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[Any]:
    return _list(_CAL_SELECT, connection, tenant_id, after, limit)


def list_policies(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[Any]:
    return _list(_POL_SELECT, connection, tenant_id, after, limit)


def list_timers(
    connection: Connection,
    tenant_id: UUID,
    *,
    after: UUID | None,
    limit: int,
    incident_id: UUID | None = None,
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if incident_id is not None:
        clauses.append("incident_id = :incident_id")
        params["incident_id"] = incident_id
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _TMR_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def list_breaches(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = (
        "SELECT id, tenant_id, timer_id, incident_id, policy_revision_id, clock_type, "
        "target_seconds, elapsed_seconds, breached_at, created_at FROM sla.breaches "
        "WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    )
    return list(connection.execute(text(sql), params).fetchall())


def breach_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "tenant_id": str(row.tenant_id),
        "timer_id": str(row.timer_id),
        "incident_id": str(row.incident_id),
        "policy_revision_id": str(row.policy_revision_id),
        "clock_type": row.clock_type,
        "target_seconds": int(row.target_seconds),
        "elapsed_seconds": int(row.elapsed_seconds),
        "breached_at": _iso(row.breached_at),
        "created_at": _iso(row.created_at),
    }


def _list(
    select: str,
    connection: Connection,
    tenant_id: UUID,
    after: UUID | None,
    limit: int,
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = select + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def find_calendar_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            "SELECT calendar_id FROM sla.idempotency_keys "
            "WHERE tenant_id = :tenant_id AND key = :key"
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None or row.calendar_id is None:
        return None
    return get_calendar(connection, tenant_id, row.calendar_id)


def find_policy_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            "SELECT policy_id FROM sla.idempotency_keys "
            "WHERE tenant_id = :tenant_id AND key = :key"
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None or row.policy_id is None:
        return None
    return get_policy(connection, tenant_id, row.policy_id)


def _current_revision(
    connection: Connection, tenant_id: UUID, policy_id: UUID, revision: int
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            _REV_SELECT
            + " WHERE tenant_id = :tenant_id AND policy_id = :policy_id AND revision = :rev"
        ),
        {"tenant_id": tenant_id, "policy_id": policy_id, "rev": revision},
    ).fetchone()
    return revision_payload(row) if row else None


def _validate_targets(targets: Any) -> dict[str, Any]:
    if not isinstance(targets, dict) or not targets:
        raise SlaValidationError("targets is required")
    cleaned: dict[str, Any] = {}
    for key, value in targets.items():
        if key not in PRIORITIES:
            raise SlaValidationError(f"unknown priority {key}")
        if not isinstance(value, dict):
            raise SlaValidationError("each priority target must be an object")
        response = int(value.get("response_minutes") or 0)
        restore = int(value.get("restore_minutes") or 0)
        if response < 0 or restore < 0:
            raise SlaValidationError("targets must be non-negative minutes")
        cleaned[key] = {"response_minutes": response, "restore_minutes": restore}
    return cleaned


def create_calendar(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    existing = find_calendar_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing
    name = str(body.get("name") or "").strip()
    if not name:
        raise SlaValidationError("name is required")
    timezone = str(body.get("timezone") or "UTC").strip() or "UTC"
    actor_id = _actor_id(connection, actor)
    calendar_id = uuid4()
    display_id = _next_id(connection, tenant_id, "sla.calendar_counters", "CAL")
    connection.execute(
        text(
            """
            INSERT INTO sla.calendars (
                id, tenant_id, display_id, name, timezone, weekly, holidays,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :name, :timezone,
                CAST(:weekly AS jsonb), CAST(:holidays AS jsonb),
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": calendar_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "name": name,
            "timezone": timezone,
            "weekly": _dump(body.get("weekly") or {}),
            "holidays": _dump(body.get("holidays") or []),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO sla.idempotency_keys (tenant_id, key, calendar_id, created_at)
            VALUES (:tenant_id, :key, :calendar_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "calendar_id": calendar_id},
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="sla.calendar_created",
        resource_type="sla.calendars",
        resource_id=str(calendar_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    created = get_calendar(connection, tenant_id, calendar_id)
    assert created is not None
    return created


def create_policy(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    existing = find_policy_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing
    name = str(body.get("name") or "").strip()
    if not name:
        raise SlaValidationError("name is required")
    targets = _validate_targets(body.get("targets"))
    pause = body.get("pause_rules") or {"states": list(DEFAULT_PAUSE_STATES)}
    if not isinstance(pause, dict):
        raise SlaValidationError("pause_rules must be an object")
    calendar_id = body.get("calendar_id")
    if calendar_id:
        calendar_id = UUID(str(calendar_id))
        if get_calendar(connection, tenant_id, calendar_id) is None:
            raise LookupError("calendar not found")
    else:
        calendar_id = None
    actor_id = _actor_id(connection, actor)
    policy_id = uuid4()
    revision_id = uuid4()
    display_id = _next_id(connection, tenant_id, "sla.policy_counters", "POL")
    connection.execute(
        text(
            """
            INSERT INTO sla.policies (
                id, tenant_id, display_id, name, service_id, calendar_id,
                current_revision, created_at, created_by, updated_at, updated_by,
                record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :name, :service_id, :calendar_id,
                1, now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": policy_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "name": name,
            "service_id": body.get("service_id"),
            "calendar_id": calendar_id,
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO sla.policy_revisions (
                id, tenant_id, policy_id, revision, targets, pause_rules, escalation,
                created_at, created_by
            )
            VALUES (
                :id, :tenant_id, :policy_id, 1, CAST(:targets AS jsonb),
                CAST(:pause AS jsonb), CAST(:escalation AS jsonb), now(), :actor_id
            )
            """
        ),
        {
            "id": revision_id,
            "tenant_id": tenant_id,
            "policy_id": policy_id,
            "targets": _dump(targets),
            "pause": _dump(pause),
            "escalation": _dump(body.get("escalation") or {}),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO sla.idempotency_keys (tenant_id, key, policy_id, created_at)
            VALUES (:tenant_id, :key, :policy_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "policy_id": policy_id},
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="sla.policy_created",
        resource_type="sla.policies",
        resource_id=str(policy_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    created = get_policy(connection, tenant_id, policy_id)
    assert created is not None
    return created


def add_policy_revision(
    connection: Connection,
    *,
    tenant_id: UUID,
    policy_id: UUID,
    actor: str,
    body: dict[str, Any],
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_POL_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": policy_id},
    ).fetchone()
    if current is None:
        raise LookupError("policy not found")
    targets = _validate_targets(body.get("targets") or (body.get("revision") or {}).get("targets"))
    prev = _current_revision(connection, tenant_id, policy_id, int(current.current_revision))
    pause = body.get("pause_rules") or (prev or {}).get("pause_rules") or {
        "states": list(DEFAULT_PAUSE_STATES)
    }
    escalation = body.get("escalation") or (prev or {}).get("escalation") or {}
    actor_id = _actor_id(connection, actor)
    next_rev = int(current.current_revision) + 1
    revision_id = uuid4()
    connection.execute(
        text(
            """
            INSERT INTO sla.policy_revisions (
                id, tenant_id, policy_id, revision, targets, pause_rules, escalation,
                created_at, created_by
            )
            VALUES (
                :id, :tenant_id, :policy_id, :revision, CAST(:targets AS jsonb),
                CAST(:pause AS jsonb), CAST(:escalation AS jsonb), now(), :actor_id
            )
            """
        ),
        {
            "id": revision_id,
            "tenant_id": tenant_id,
            "policy_id": policy_id,
            "revision": next_rev,
            "targets": _dump(targets),
            "pause": _dump(pause),
            "escalation": _dump(escalation),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            UPDATE sla.policies SET
                current_revision = :revision,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "revision": next_rev,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": policy_id,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="sla.policy_revised",
        resource_type="sla.policies",
        resource_id=str(policy_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} revision {next_rev}",
        created_by=actor_id,
    )
    updated = get_policy(connection, tenant_id, policy_id)
    assert updated is not None
    return updated


def _match_policy(connection: Connection, tenant_id: UUID, service_id: str | None) -> Any:
    if service_id:
        row = connection.execute(
            text(_POL_SELECT + " WHERE tenant_id = :tenant_id AND service_id = :service_id"),
            {"tenant_id": tenant_id, "service_id": service_id},
        ).fetchone()
        if row is not None:
            return row
    return connection.execute(
        text(
            _POL_SELECT
            + " WHERE tenant_id = :tenant_id AND service_id IS NULL "
            + "ORDER BY created_at ASC LIMIT 1"
        ),
        {"tenant_id": tenant_id},
    ).fetchone()


def _calendar_for_policy(
    connection: Connection, tenant_id: UUID, calendar_id: UUID | None
) -> dict[str, Any] | None:
    if calendar_id is None:
        return None
    cal = get_calendar(connection, tenant_id, calendar_id)
    if cal is None:
        return None
    return {"timezone": cal["timezone"], "weekly": cal["weekly"], "holidays": cal["holidays"]}


def _insert_timer(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    policy_id: UUID,
    revision_id: UUID,
    clock_type: str,
    target_minutes: int,
    actor_id: UUID,
    calendar: dict[str, Any] | None,
) -> UUID:
    timer_id = uuid4()
    display_id = _next_id(connection, tenant_id, "sla.timer_counters", "TMR")
    target_seconds = int(target_minutes) * 60
    now = datetime.now(UTC)
    due = due_at_wall(now, float(target_seconds))
    status = "running"
    running_since = now
    if target_seconds <= 0:
        status = "breached"
        running_since = None
    connection.execute(
        text(
            """
            INSERT INTO sla.timers (
                id, tenant_id, display_id, incident_id, policy_id, policy_revision_id,
                clock_type, status, target_seconds, elapsed_seconds, running_since,
                due_at, created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :incident_id, :policy_id, :rev_id,
                :clock_type, :status, :target_seconds, :elapsed, :running_since,
                :due_at, now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": timer_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "incident_id": incident_id,
            "policy_id": policy_id,
            "rev_id": revision_id,
            "clock_type": clock_type,
            "status": status,
            "target_seconds": target_seconds,
            "elapsed": target_seconds if status == "breached" else 0,
            "running_since": running_since,
            "due_at": due,
            "actor_id": actor_id,
        },
    )
    if status == "breached":
        _record_breach(
            connection,
            tenant_id=tenant_id,
            timer_id=timer_id,
            incident_id=incident_id,
            revision_id=revision_id,
            clock_type=clock_type,
            target_seconds=target_seconds,
            elapsed_seconds=target_seconds,
            actor_id=actor_id,
        )
    _ = calendar
    return timer_id


def _record_breach(
    connection: Connection,
    *,
    tenant_id: UUID,
    timer_id: UUID,
    incident_id: UUID,
    revision_id: UUID,
    clock_type: str,
    target_seconds: int,
    elapsed_seconds: int,
    actor_id: UUID,
) -> None:
    existing = connection.execute(
        text(
            "SELECT id FROM sla.breaches WHERE tenant_id = :tenant_id AND timer_id = :timer_id"
        ),
        {"tenant_id": tenant_id, "timer_id": timer_id},
    ).fetchone()
    if existing is not None:
        return
    breach_id = uuid4()
    connection.execute(
        text(
            """
            INSERT INTO sla.breaches (
                id, tenant_id, timer_id, incident_id, policy_revision_id, clock_type,
                target_seconds, elapsed_seconds, breached_at, created_at, created_by
            )
            VALUES (
                :id, :tenant_id, :timer_id, :incident_id, :rev_id, :clock_type,
                :target_seconds, :elapsed_seconds, now(), now(), :actor_id
            )
            """
        ),
        {
            "id": breach_id,
            "tenant_id": tenant_id,
            "timer_id": timer_id,
            "incident_id": incident_id,
            "rev_id": revision_id,
            "clock_type": clock_type,
            "target_seconds": target_seconds,
            "elapsed_seconds": elapsed_seconds,
            "actor_id": actor_id,
        },
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=BREACHED_TYPE,
        aggregate_id=timer_id,
        payload={
            "incident_id": str(incident_id),
            "clock_type": clock_type,
            "timer_id": str(timer_id),
        },
        created_by=actor_id,
    )


def on_incident_created(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident: dict[str, Any],
    actor: str,
    correlation_id: UUID | None = None,
) -> None:
    _ = actor
    _ = correlation_id
    policy = _match_policy(connection, tenant_id, incident.get("service_id"))
    if policy is None:
        return
    revision = _current_revision(
        connection, tenant_id, policy.id, int(policy.current_revision)
    )
    if revision is None:
        return
    targets = revision["targets"].get(incident.get("priority") or "P4") or {}
    actor_id = PLATFORM_ACTOR_ID
    calendar = _calendar_for_policy(connection, tenant_id, policy.calendar_id)
    incident_id = UUID(incident["id"])
    if "response_minutes" in targets:
        _insert_timer(
            connection,
            tenant_id=tenant_id,
            incident_id=incident_id,
            policy_id=policy.id,
            revision_id=UUID(revision["id"]),
            clock_type="response",
            target_minutes=int(targets["response_minutes"]),
            actor_id=actor_id,
            calendar=calendar,
        )
    if "restore_minutes" in targets:
        _insert_timer(
            connection,
            tenant_id=tenant_id,
            incident_id=incident_id,
            policy_id=policy.id,
            revision_id=UUID(revision["id"]),
            clock_type="restore",
            target_minutes=int(targets["restore_minutes"]),
            actor_id=actor_id,
            calendar=calendar,
        )


def on_incident_transitioned(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident: dict[str, Any],
    previous_state: str,
    target: str,
    actor: str,
    correlation_id: UUID | None = None,
) -> None:
    _ = actor
    _ = correlation_id
    incident_id = UUID(incident["id"])
    rows = connection.execute(
        text(
            _TMR_SELECT
            + " WHERE tenant_id = :tenant_id AND incident_id = :incident_id"
        ),
        {"tenant_id": tenant_id, "incident_id": incident_id},
    ).fetchall()
    if not rows:
        return
    policy_row = connection.execute(
        text(_POL_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": rows[0].policy_id},
    ).fetchone()
    calendar = (
        _calendar_for_policy(connection, tenant_id, policy_row.calendar_id)
        if policy_row
        else None
    )
    pause_states = set(DEFAULT_PAUSE_STATES)
    rev = connection.execute(
        text(_REV_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": rows[0].policy_revision_id},
    ).fetchone()
    if rev is not None:
        pause_states = set(_load(rev.pause_rules).get("states") or DEFAULT_PAUSE_STATES)
    actor_id = PLATFORM_ACTOR_ID
    now = datetime.now(UTC)
    for row in rows:
        if row.status in {"met", "breached", "cancelled"}:
            continue
        elapsed = int(row.elapsed_seconds)
        if row.status == "running" and row.running_since is not None:
            elapsed += int(
                business_elapsed(calendar, row.running_since, now)
            )
        status = row.status
        running_since = row.running_since
        target_seconds = int(row.target_seconds)
        if target == "cancelled":
            status = "cancelled"
            running_since = None
        elif row.clock_type == "response" and previous_state == "new":
            status = "breached" if elapsed >= target_seconds else "met"
            running_since = None
        elif row.clock_type == "restore" and target in {"resolved", "closed"}:
            status = "breached" if elapsed >= target_seconds else "met"
            running_since = None
        elif target in pause_states:
            status = "breached" if elapsed >= target_seconds else "paused"
            running_since = None
        elif row.status == "paused" and target not in pause_states:
            status = "running"
            running_since = now
        if status == "running" and elapsed >= target_seconds:
            status = "breached"
            running_since = None
        connection.execute(
            text(
                """
                UPDATE sla.timers SET
                    status = :status,
                    elapsed_seconds = :elapsed,
                    running_since = :running_since,
                    updated_at = now(),
                    updated_by = :actor_id,
                    record_version = record_version + 1
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {
                "status": status,
                "elapsed": elapsed,
                "running_since": running_since,
                "actor_id": actor_id,
                "tenant_id": tenant_id,
                "id": row.id,
            },
        )
        if status == "breached":
            _record_breach(
                connection,
                tenant_id=tenant_id,
                timer_id=row.id,
                incident_id=incident_id,
                revision_id=row.policy_revision_id,
                clock_type=row.clock_type,
                target_seconds=int(row.target_seconds),
                elapsed_seconds=elapsed,
                actor_id=actor_id,
            )


def evaluate_open_timers(connection: Connection, tenant_id: UUID) -> int:
    """Mark running timers that have exhausted their target. Used by GET."""
    rows = connection.execute(
        text(
            _TMR_SELECT
            + " WHERE tenant_id = :tenant_id AND status IN ('running', 'paused')"
        ),
        {"tenant_id": tenant_id},
    ).fetchall()
    now = datetime.now(UTC)
    breached = 0
    for row in rows:
        policy_row = connection.execute(
            text(_POL_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
            {"tenant_id": tenant_id, "id": row.policy_id},
        ).fetchone()
        calendar = (
            _calendar_for_policy(connection, tenant_id, policy_row.calendar_id)
            if policy_row
            else None
        )
        elapsed = int(row.elapsed_seconds)
        if row.status == "running" and row.running_since is not None:
            elapsed += int(business_elapsed(calendar, row.running_since, now))
        if elapsed < int(row.target_seconds):
            continue
        connection.execute(
            text(
                """
                UPDATE sla.timers SET
                    status = 'breached',
                    elapsed_seconds = :elapsed,
                    running_since = NULL,
                    updated_at = now(),
                    record_version = record_version + 1
                WHERE tenant_id = :tenant_id AND id = :id AND status IN ('running', 'paused')
                """
            ),
            {"elapsed": elapsed, "tenant_id": tenant_id, "id": row.id},
        )
        _record_breach(
            connection,
            tenant_id=tenant_id,
            timer_id=row.id,
            incident_id=row.incident_id,
            revision_id=row.policy_revision_id,
            clock_type=row.clock_type,
            target_seconds=int(row.target_seconds),
            elapsed_seconds=elapsed,
            actor_id=PLATFORM_ACTOR_ID,
        )
        breached += 1
    return breached
