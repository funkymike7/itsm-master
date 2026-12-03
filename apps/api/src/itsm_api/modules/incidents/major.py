"""Major-incident coordination overlay. Record-only comms. Execute unchanged."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.incidents.service import get_incident
from itsm_api.modules.incidents.types import (
    CADENCES,
    CHANNELS,
    COMM_RECORDED,
    MAJOR_DECLARED,
    MAJOR_STAND_DOWN,
    PIR_RECORDED,
    AuditUnavailableError,
    IdentityUnavailableError,
    MajorConflictError,
    MajorValidationError,
)
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue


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


def _load_major(connection: Connection, tenant_id: UUID, incident_id: UUID) -> Any:
    return connection.execute(
        text(
            """
            SELECT incident_id, commander_subject, communications_cadence, status,
                   declared_at, declared_by, stand_down_at, stand_down_reason,
                   record_version, created_at, updated_at
            FROM incident.major_incidents
            WHERE tenant_id = :tenant_id AND incident_id = :incident_id
            """
        ),
        {"tenant_id": tenant_id, "incident_id": incident_id},
    ).fetchone()


def major_payload(row: Any) -> dict[str, Any]:
    return {
        "incident_id": str(row.incident_id),
        "commander": row.commander_subject,
        "communications_cadence": row.communications_cadence,
        "status": row.status,
        "declared_at": _iso(row.declared_at),
        "declared_by": row.declared_by,
        "stand_down_at": _iso(row.stand_down_at),
        "stand_down_reason": row.stand_down_reason,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def find_overlay_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT kind, resource_id FROM incident.overlay_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return {"kind": row.kind, "resource_id": row.resource_id}


def _bind_idempotency(
    connection: Connection,
    *,
    tenant_id: UUID,
    key: str,
    kind: str,
    resource_id: UUID,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO incident.overlay_idempotency_keys (
                tenant_id, key, kind, resource_id, created_at
            )
            VALUES (:tenant_id, :key, :kind, :resource_id, now())
            """
        ),
        {
            "tenant_id": tenant_id,
            "key": key,
            "kind": kind,
            "resource_id": resource_id,
        },
    )


def _timeline(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    kind: str,
    summary: str,
    actor: str,
    actor_id: UUID,
) -> UUID:
    event_id = uuid4()
    connection.execute(
        text(
            """
            INSERT INTO incident.timeline_events (
                id, tenant_id, incident_id, kind, summary, actor,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :incident_id, :kind, :summary, :actor,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": event_id,
            "tenant_id": tenant_id,
            "incident_id": incident_id,
            "kind": kind,
            "summary": summary,
            "actor": actor,
            "actor_id": actor_id,
        },
    )
    return event_id


def get_major(connection: Connection, tenant_id: UUID, incident_id: UUID) -> dict[str, Any] | None:
    incident = get_incident(connection, tenant_id, incident_id)
    if incident is None:
        return None
    row = _load_major(connection, tenant_id, incident_id)
    if row is None:
        return {"incident": incident, "major": None}
    return {"incident": incident, "major": major_payload(row)}


def list_timeline(
    connection: Connection, tenant_id: UUID, incident_id: UUID
) -> dict[str, Any] | None:
    incident = get_incident(connection, tenant_id, incident_id)
    if incident is None:
        return None
    rows = connection.execute(
        text(
            """
            SELECT id, kind, summary, actor, created_at
            FROM incident.timeline_events
            WHERE tenant_id = :tenant_id AND incident_id = :incident_id
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"tenant_id": tenant_id, "incident_id": incident_id},
    ).fetchall()
    return {
        "incident_id": str(incident_id),
        "data": [
            {
                "id": str(row.id),
                "kind": row.kind,
                "summary": row.summary,
                "actor": row.actor,
                "occurred_at": _iso(row.created_at),
            }
            for row in rows
        ],
    }


def list_pirs(connection: Connection, tenant_id: UUID, incident_id: UUID) -> dict[str, Any] | None:
    incident = get_incident(connection, tenant_id, incident_id)
    if incident is None:
        return None
    rows = connection.execute(
        text(
            """
            SELECT id, display_id, summary, what_happened, contributing_factors,
                   follow_ups, record_version, created_at, updated_at
            FROM incident.post_incident_reviews
            WHERE tenant_id = :tenant_id AND incident_id = :incident_id
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"tenant_id": tenant_id, "incident_id": incident_id},
    ).fetchall()
    return {
        "incident_id": str(incident_id),
        "incident_state": incident["state"],
        "data": [_pir_payload(row) for row in rows],
    }


def _pir_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "summary": row.summary,
        "what_happened": row.what_happened,
        "contributing_factors": row.contributing_factors,
        "follow_ups": row.follow_ups,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _require_incident(connection: Connection, tenant_id: UUID, incident_id: UUID) -> dict[str, Any]:
    incident = get_incident(connection, tenant_id, incident_id)
    if incident is None:
        raise LookupError("incident was not found")
    return incident


def declare_major(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    incident = _require_incident(connection, tenant_id, incident_id)
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    commander = str(payload.get("commander") or actor).strip()
    if not commander:
        raise MajorValidationError("commander is required")
    cadence = str(payload.get("communications_cadence") or "").strip()
    if cadence not in CADENCES:
        raise MajorValidationError("communications_cadence must be 15m, 30m, 1h, 2h, or 4h")
    existing = _load_major(connection, tenant_id, incident_id)
    if existing is not None:
        raise MajorConflictError("incident is already declared major")
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            INSERT INTO incident.major_incidents (
                tenant_id, incident_id, commander_subject, communications_cadence,
                status, declared_at, declared_by,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :tenant_id, :incident_id, :commander, :cadence,
                'active', now(), :actor,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "tenant_id": tenant_id,
            "incident_id": incident_id,
            "commander": commander,
            "cadence": cadence,
            "actor": actor,
            "actor_id": actor_id,
        },
    )
    _timeline(
        connection,
        tenant_id=tenant_id,
        incident_id=incident_id,
        kind="declared",
        summary=f"major declared commander={commander} cadence={cadence}",
        actor=actor,
        actor_id=actor_id,
    )
    if idempotency_key:
        _bind_idempotency(
            connection,
            tenant_id=tenant_id,
            key=idempotency_key,
            kind="major_declare",
            resource_id=incident_id,
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="incident.major_declared",
        resource_type="incident.incidents",
        resource_id=str(incident_id),
        correlation_id=correlation_id,
        summary=f"{incident['display_id']} major active commander={commander}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=MAJOR_DECLARED,
            aggregate_id=incident_id,
            correlation_id=correlation_id,
            payload={
                "display_id": incident["display_id"],
                "priority": incident["priority"],
                "state": incident["state"],
            },
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    row = _load_major(connection, tenant_id, incident_id)
    assert row is not None
    overlay = major_payload(row)
    overlay["priority"] = incident["priority"]
    overlay["state"] = incident["state"]
    overlay["display_id"] = incident["display_id"]
    return overlay


def stand_down_major(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    incident = _require_incident(connection, tenant_id, incident_id)
    row = _load_major(connection, tenant_id, incident_id)
    if row is None:
        raise MajorConflictError("incident is not declared major")
    if row.status == "stand_down":
        raise MajorConflictError("major incident already stood down")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    reason = str(payload.get("reason") or "stood down").strip()
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE incident.major_incidents
            SET status = 'stand_down',
                stand_down_at = now(),
                stand_down_reason = :reason,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND incident_id = :incident_id
            """
        ),
        {
            "tenant_id": tenant_id,
            "incident_id": incident_id,
            "reason": reason,
            "actor_id": actor_id,
        },
    )
    _timeline(
        connection,
        tenant_id=tenant_id,
        incident_id=incident_id,
        kind="stand_down",
        summary=f"major stand-down reason={reason}",
        actor=actor,
        actor_id=actor_id,
    )
    if idempotency_key:
        _bind_idempotency(
            connection,
            tenant_id=tenant_id,
            key=idempotency_key,
            kind="major_stand_down",
            resource_id=incident_id,
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="incident.major_stand_down",
        resource_type="incident.incidents",
        resource_id=str(incident_id),
        correlation_id=correlation_id,
        summary=f"{incident['display_id']} major stand_down",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=MAJOR_STAND_DOWN,
            aggregate_id=incident_id,
            correlation_id=correlation_id,
            payload={"display_id": incident["display_id"], "state": incident["state"]},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = _load_major(connection, tenant_id, incident_id)
    assert loaded is not None
    overlay = major_payload(loaded)
    overlay["priority"] = incident["priority"]
    overlay["state"] = incident["state"]
    overlay["display_id"] = incident["display_id"]
    return overlay


def record_communication(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    incident = _require_incident(connection, tenant_id, incident_id)
    if _load_major(connection, tenant_id, incident_id) is None:
        raise MajorConflictError("incident is not declared major")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    channel = str(payload.get("channel") or "").strip()
    if channel not in CHANNELS:
        raise MajorValidationError("channel is not a supported communications record")
    audience = str(payload.get("audience") or "").strip()
    text_body = str(payload.get("body") or "").strip()
    if not audience or not text_body:
        raise MajorValidationError("audience and body are required")
    actor_id = _actor_id(connection, actor)
    comm_id = uuid4()
    connection.execute(
        text(
            """
            INSERT INTO incident.communications (
                id, tenant_id, incident_id, channel, audience, body, delivered,
                recorded_at, created_at, created_by, updated_at, updated_by,
                record_version
            )
            VALUES (
                :id, :tenant_id, :incident_id, :channel, :audience, :body, FALSE,
                now(), now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": comm_id,
            "tenant_id": tenant_id,
            "incident_id": incident_id,
            "channel": channel,
            "audience": audience,
            "body": text_body,
            "actor_id": actor_id,
        },
    )
    _timeline(
        connection,
        tenant_id=tenant_id,
        incident_id=incident_id,
        kind="update",
        summary=f"communication recorded channel={channel} delivered=false",
        actor=actor,
        actor_id=actor_id,
    )
    if idempotency_key:
        _bind_idempotency(
            connection,
            tenant_id=tenant_id,
            key=idempotency_key,
            kind="communication",
            resource_id=comm_id,
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="incident.communication_recorded",
        resource_type="incident.communications",
        resource_id=str(comm_id),
        correlation_id=correlation_id,
        summary=f"{incident['display_id']} comms {channel} delivered=false",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=COMM_RECORDED,
            aggregate_id=incident_id,
            correlation_id=correlation_id,
            payload={"channel": channel, "delivered": False},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    return {
        "id": str(comm_id),
        "incident_id": str(incident_id),
        "channel": channel,
        "audience": audience,
        "body": text_body,
        "delivered": False,
        "record_version": 1,
        "state": incident["state"],
        "priority": incident["priority"],
    }


def record_pir(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    incident = _require_incident(connection, tenant_id, incident_id)
    if _load_major(connection, tenant_id, incident_id) is None:
        raise MajorConflictError("incident is not declared major")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    summary = str(payload.get("summary") or "").strip()
    if not summary:
        raise MajorValidationError("summary is required")
    actor_id = _actor_id(connection, actor)
    pir_id = uuid4()
    display = _next_pir_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO incident.post_incident_reviews (
                id, tenant_id, incident_id, display_id, summary, what_happened,
                contributing_factors, follow_ups,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :incident_id, :display_id, :summary, :what_happened,
                :contributing_factors, :follow_ups,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": pir_id,
            "tenant_id": tenant_id,
            "incident_id": incident_id,
            "display_id": display,
            "summary": summary,
            "what_happened": payload.get("what_happened"),
            "contributing_factors": payload.get("contributing_factors"),
            "follow_ups": payload.get("follow_ups"),
            "actor_id": actor_id,
        },
    )
    _timeline(
        connection,
        tenant_id=tenant_id,
        incident_id=incident_id,
        kind="pir_opened",
        summary=f"PIR {display} recorded; incident remains {incident['state']}",
        actor=actor,
        actor_id=actor_id,
    )
    if idempotency_key:
        _bind_idempotency(
            connection,
            tenant_id=tenant_id,
            key=idempotency_key,
            kind="pir",
            resource_id=pir_id,
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="incident.pir_recorded",
        resource_type="incident.post_incident_reviews",
        resource_id=str(pir_id),
        correlation_id=correlation_id,
        summary=f"{display} for {incident['display_id']} state={incident['state']}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=PIR_RECORDED,
            aggregate_id=incident_id,
            correlation_id=correlation_id,
            payload={
                "display_id": display,
                "incident_state": incident["state"],
                "closed": incident["state"] == "closed",
            },
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = connection.execute(
        text(
            """
            SELECT id, display_id, summary, what_happened, contributing_factors,
                   follow_ups, record_version, created_at, updated_at
            FROM incident.post_incident_reviews
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": pir_id},
    ).fetchone()
    assert loaded is not None
    result = _pir_payload(loaded)
    result["incident_id"] = str(incident_id)
    result["incident_state"] = incident["state"]
    result["priority"] = incident["priority"]
    return result


def _next_pir_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO incident.pir_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = incident.pir_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"PIR-{int(row.last_value):07d}"
