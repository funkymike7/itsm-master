"""Event-to-ITSM record links. Ticket status is never copied onto events."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.events.types import EventValidationError

RELATED_TYPES = (
    "INCIDENT",
    "MAJOR_INCIDENT",
    "PROBLEM",
    "KNOWN_ERROR",
    "CHANGE",
    "RELEASE",
    "CI",
    "SERVICE",
    "SERVICE_REQUEST",
    "WORK_ORDER",
    "KNOWLEDGE",
    "REMEDIATION_DEFINITION",
    "REMEDIATION_EXECUTION",
    "MAINTENANCE_WINDOW",
    "SLA",
    "EXTERNAL_RECORD",
)

LINK_REL_TYPES = (
    "ASSOCIATED",
    "SUSPECTED",
    "CONFIRMED",
    "RELATED_CHANGE",
    "EVIDENCE_FOR",
    "CAUSED_BY",
)

LINK_STATUSES = ("ACTIVE", "INACTIVE", "ARCHIVED")
CREATION_METHODS = ("MANUAL", "SYSTEM", "SEED")

_INTERNAL_TABLES = {
    "INCIDENT": "incident.incidents",
    "PROBLEM": "problem.problems",
    "CHANGE": "change.changes",
    "RELEASE": "change.releases",
    "CI": "cmdb.items",
    "SERVICE": "cmdb.items",
    "SERVICE_REQUEST": "request.requests",
    "WORK_ORDER": "request.work_orders",
    "MAINTENANCE_WINDOW": "events.maintenance_windows",
}


class LinkValidationError(EventValidationError):
    """Record link body or constraint is not valid."""

    def __init__(self, message: str, *, code: str = "invalid_link") -> None:
        super().__init__(message)
        self.code = code


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _next_display(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO events.record_link_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = events.record_link_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"ELNK-{int(row.last_value):07d}"


def _parse_uuid(value: Any, *, field: str) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except (TypeError, ValueError) as exc:
        raise LinkValidationError(f"{field} is not a UUID", code="invalid_link") from exc


def _require_event(connection: Connection, tenant_id: UUID, event_id: UUID) -> Any:
    row = connection.execute(
        text(
            """
            SELECT id, display_id, status
            FROM events.normalized
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": event_id},
    ).fetchone()
    if row is None:
        raise LinkValidationError("Event not found in this tenant", code="event_not_found")
    return row


def _require_related(
    connection: Connection, tenant_id: UUID, related_type: str, related_id: UUID
) -> str | None:
    table = _INTERNAL_TABLES.get(related_type)
    if table is None:
        return None
    row = connection.execute(
        text(
            f"""
            SELECT display_id FROM {table}
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": related_id},
    ).fetchone()
    if row is None:
        raise LinkValidationError(
            f"{related_type} not found in this tenant", code="related_not_found"
        )
    return row.display_id


def _link_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "event_id": str(row.event_id),
        "related_type": row.related_type,
        "related_id": str(row.related_id) if row.related_id else None,
        "related_display_id": row.related_display_id,
        "related_system": row.related_system,
        "relationship_type": row.relationship_type,
        "status": row.status,
        "confidence": float(row.confidence) if row.confidence is not None else None,
        "evidence": row.evidence if isinstance(row.evidence, dict) else {},
        "creation_method": row.creation_method,
        "revision": int(row.revision),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_record_link(
    connection: Connection, tenant_id: UUID, link_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, tenant_id, display_id, event_id, related_type, related_id,
                   related_display_id, related_system, relationship_type, status,
                   confidence, evidence, creation_method, revision,
                   created_at, updated_at
            FROM events.record_links
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": link_id},
    ).fetchone()
    return _link_payload(row) if row else None


def list_record_links(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT id, tenant_id, display_id, event_id, related_type, related_id,
                   related_display_id, related_system, relationship_type, status,
                   confidence, evidence, creation_method, revision,
                   created_at, updated_at
            FROM events.record_links
            WHERE tenant_id = :tenant_id AND event_id = :event_id
            ORDER BY created_at ASC, display_id ASC
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).fetchall()
    return [_link_payload(row) for row in rows]


def upsert_record_link(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    """Create or reuse an active link. Does not write event.status."""
    related_type = str(body.get("related_type") or "").strip().upper()
    if related_type not in RELATED_TYPES:
        raise LinkValidationError("related_type is not a canonical type", code="unknown_type")
    relationship_type = str(body.get("relationship_type") or "ASSOCIATED").strip().upper()
    if relationship_type not in LINK_REL_TYPES:
        raise LinkValidationError(
            "relationship_type is not a canonical link type", code="unknown_type"
        )
    status = str(body.get("status") or "ACTIVE").strip().upper()
    if status not in LINK_STATUSES:
        raise LinkValidationError("status is not a valid link state", code="invalid_status")
    method = str(body.get("creation_method") or "SYSTEM").strip().upper()
    if method not in CREATION_METHODS:
        raise LinkValidationError("creation_method is invalid", code="invalid_link")
    event_id = _parse_uuid(body.get("event_id"), field="event_id")
    _require_event(connection, tenant_id, event_id)
    related_id_raw = body.get("related_id")
    related_id = _parse_uuid(related_id_raw, field="related_id") if related_id_raw else None
    related_display = body.get("related_display_id")
    if related_id is not None:
        looked_up = _require_related(connection, tenant_id, related_type, related_id)
        related_display = related_display or looked_up
    if related_id is None and not related_display:
        raise LinkValidationError("related_id or related_display_id is required")
    confidence = body.get("confidence")
    if confidence is not None and confidence != "":
        try:
            number = Decimal(str(confidence))
        except Exception as exc:
            raise LinkValidationError("confidence must be numeric") from exc
        if number < 0 or number > 100:
            raise LinkValidationError("confidence must be between 0 and 100")
        confidence = number
    else:
        confidence = None
    evidence = body.get("evidence") if isinstance(body.get("evidence"), dict) else {}

    if related_id is not None:
        existing = connection.execute(
            text(
                """
                SELECT id FROM events.record_links
                WHERE tenant_id = :tenant_id AND event_id = :event_id
                  AND related_type = :related_type AND related_id = :related_id
                  AND relationship_type = :relationship_type AND status = 'ACTIVE'
                """
            ),
            {
                "tenant_id": tenant_id,
                "event_id": event_id,
                "related_type": related_type,
                "related_id": related_id,
                "relationship_type": relationship_type,
            },
        ).fetchone()
        if existing is not None:
            payload = get_record_link(connection, tenant_id, existing.id)
            assert payload is not None
            return payload

    actor_id = _actor_id(connection, actor)
    link_id = uuid4()
    display_id = _next_display(connection, tenant_id)
    try:
        connection.execute(
            text(
                """
                INSERT INTO events.record_links (
                    id, tenant_id, display_id, event_id, related_type, related_id,
                    related_display_id, related_system, relationship_type, status,
                    confidence, evidence, creation_method, revision,
                    created_at, created_by, updated_at, updated_by
                )
                VALUES (
                    :id, :tenant_id, :display_id, :event_id, :related_type, :related_id,
                    :related_display_id, :related_system, :relationship_type, :status,
                    :confidence, CAST(:evidence AS jsonb), :creation_method, 1,
                    now(), :created_by, now(), :updated_by
                )
                """
            ),
            {
                "id": link_id,
                "tenant_id": tenant_id,
                "display_id": display_id,
                "event_id": event_id,
                "related_type": related_type,
                "related_id": related_id,
                "related_display_id": related_display,
                "related_system": body.get("related_system") or "itsm-master",
                "relationship_type": relationship_type,
                "status": status,
                "confidence": confidence,
                "evidence": json.dumps(evidence),
                "creation_method": method,
                "created_by": actor_id,
                "updated_by": actor_id,
            },
        )
    except IntegrityError as exc:
        raise LinkValidationError("Duplicate live record link", code="duplicate_live_link") from exc

    payload = get_record_link(connection, tenant_id, link_id)
    assert payload is not None
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="event.record_link.created",
        resource_type="event_record_link",
        resource_id=str(link_id),
        correlation_id=correlation_id,
        summary=f"{related_type} {display_id}",
        created_by=actor_id,
    )
    return payload


def deactivate_record_link(
    connection: Connection,
    *,
    tenant_id: UUID,
    link_id: UUID,
    actor: str,
) -> dict[str, Any]:
    """Set link INACTIVE. Does not change event or ticket status."""
    current = get_record_link(connection, tenant_id, link_id)
    if current is None:
        raise LinkValidationError("Record link not found", code="link_not_found")
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE events.record_links SET
                status = 'INACTIVE',
                revision = revision + 1,
                updated_at = now(),
                updated_by = :actor_id
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"actor_id": actor_id, "tenant_id": tenant_id, "id": link_id},
    )
    payload = get_record_link(connection, tenant_id, link_id)
    assert payload is not None
    return payload


def itsm_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any]:
    event = _require_event(connection, tenant_id, event_id)
    links = list_record_links(connection, tenant_id, event_id)
    return {
        "event_id": str(event_id),
        "event_status": event.status,
        "links": links,
        "independent_lifecycle": True,
    }
