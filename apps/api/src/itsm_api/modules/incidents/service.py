"""Incident writes share a transaction with audit and outbox."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.incidents.priority import (
    PriorityError,
    calculate_priority,
    canonicalize_impact,
    canonicalize_urgency,
)
from itsm_api.modules.incidents.states import PENDING_STATES, validate_transition
from itsm_api.modules.outbox.service import enqueue
from itsm_api.modules.sla.service import on_incident_created, on_incident_transitioned

CREATE_TYPE = "incident.created"
UPDATE_TYPE = "incident.updated"
RESOLVED_TYPE = "incident.resolved"
REOPENED_TYPE = "incident.reopened"


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _next_display_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO incident.display_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = incident.display_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"INC-{int(row.last_value):07d}"


def _add_activity(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    kind: str,
    visibility: str,
    body: str | None,
    actor: str,
    actor_id: UUID,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO incident.activities (
                id, tenant_id, incident_id, kind, visibility, body, actor,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :incident_id, :kind, :visibility, :body, :actor,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "incident_id": incident_id,
            "kind": kind,
            "visibility": visibility,
            "body": body,
            "actor": actor,
            "actor_id": actor_id,
        },
    )


def _activities(connection: Connection, tenant_id: UUID, incident_id: UUID) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT id, kind, visibility, body, actor, created_at
            FROM incident.activities
            WHERE tenant_id = :tenant_id AND incident_id = :incident_id
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"tenant_id": tenant_id, "incident_id": incident_id},
    ).fetchall()
    return [
        {
            "id": str(row.id),
            "kind": row.kind,
            "visibility": row.visibility,
            "body": row.body,
            "actor": row.actor,
            "occurred_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


def to_payload(
    row: Any,
    activities: list[dict[str, Any]] | None = None,
    *,
    queued_investigation: bool | None = None,
) -> dict[str, Any]:
    queued = (
        queued_investigation
        if queued_investigation is not None
        else bool(getattr(row, "queued_investigation", False))
    )
    payload = {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "source": row.source,
        "summary": row.summary,
        "description": row.description,
        "impact": row.impact,
        "urgency": row.urgency,
        "priority": row.priority,
        "state": row.state,
        "service_id": row.service_id,
        "configuration_item_id": row.configuration_item_id,
        "configuration_item_uuid": str(row.configuration_item_uuid)
        if getattr(row, "configuration_item_uuid", None)
        else None,
        "service_uuid": str(row.service_uuid) if getattr(row, "service_uuid", None) else None,
        "assignment_group": row.assignment_group,
        "assignee": row.assignee,
        "operational_category": row.operational_category,
        "product_category": row.product_category,
        "pending_reason": row.pending_reason,
        "resolution": row.resolution,
        "queued_investigation": queued,
        "recovery_review_required": bool(
            getattr(row, "recovery_review_required", False)
        ),
        "record_version": int(row.record_version),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }
    if activities is not None:
        payload["activities"] = activities
    return payload


_SELECT = """
    SELECT id, tenant_id, display_id, source, summary, description,
           impact, urgency, priority, state, service_id, configuration_item_id,
           configuration_item_uuid, service_uuid,
           assignment_group, assignee, operational_category, product_category,
           pending_reason, resolution, queued_investigation,
           recovery_review_required,
           created_at, updated_at, record_version
    FROM incident.incidents
"""


def get_incident(
    connection: Connection, tenant_id: UUID, incident_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": incident_id},
    ).fetchone()
    if row is None:
        return None
    payload = to_payload(row, _activities(connection, tenant_id, incident_id))
    payload["related_events"] = _related_events(connection, tenant_id, incident_id)
    payload["related_knowledge"] = _related_knowledge(connection, tenant_id, incident_id)
    return payload


def _related_events(
    connection: Connection, tenant_id: UUID, incident_id: UUID
) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT n.id, n.display_id, n.summary, n.severity, n.status, n.fingerprint
            FROM incident.event_links l
            JOIN events.normalized n
              ON n.tenant_id = l.tenant_id AND n.id = l.event_id
            WHERE l.tenant_id = :tenant_id AND l.incident_id = :incident_id
            ORDER BY n.created_at ASC, n.id ASC
            """
        ),
        {"tenant_id": tenant_id, "incident_id": incident_id},
    ).fetchall()
    return [
        {
            "id": str(row.id),
            "display_id": row.display_id,
            "summary": row.summary,
            "severity": row.severity,
            "status": row.status,
            "fingerprint": row.fingerprint,
        }
        for row in rows
    ]


def _related_knowledge(
    connection: Connection, tenant_id: UUID, incident_id: UUID
) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT a.id, a.display_id, a.lifecycle, l.solution_id
            FROM knowledge.incident_links l
            JOIN knowledge.articles a
              ON a.tenant_id = l.tenant_id AND a.id = l.article_id
            WHERE l.tenant_id = :tenant_id AND l.incident_id = :incident_id
            ORDER BY a.display_id ASC, a.id ASC
            """
        ),
        {"tenant_id": tenant_id, "incident_id": incident_id},
    ).fetchall()
    return [
        {
            "id": str(row.id),
            "display_id": row.display_id,
            "lifecycle": row.lifecycle,
            "solution_id": str(row.solution_id) if row.solution_id else None,
        }
        for row in rows
    ]


def list_incidents(
    connection: Connection,
    tenant_id: UUID,
    *,
    after: UUID | None,
    limit: int,
    state: str | None = None,
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if state:
        clauses.append("state = :state")
        params["state"] = state
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def find_by_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT incident_id FROM incident.idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_incident(connection, tenant_id, row.incident_id)


def create_incident(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    existing = find_by_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing

    impact = canonicalize_impact(body.get("impact"))
    urgency = canonicalize_urgency(body.get("urgency"))
    priority = calculate_priority(impact, urgency)
    summary = str(body.get("summary") or "").strip()
    if not summary:
        raise PriorityError("summary is required")
    source = str(body.get("source") or "user").strip() or "user"
    actor_id = _actor_id(connection, actor)
    incident_id = uuid4()
    display_id = _next_display_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO incident.incidents (
                id, tenant_id, display_id, source, summary, description,
                impact, urgency, priority, state, service_id, configuration_item_id,
                assignment_group, assignee, operational_category, product_category,
                pending_reason, resolution,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :source, :summary, :description,
                :impact, :urgency, :priority, 'new', :service_id, :configuration_item_id,
                :assignment_group, :assignee, :operational_category, :product_category,
                NULL, NULL,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": incident_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "source": source,
            "summary": summary,
            "description": body.get("description"),
            "impact": impact,
            "urgency": urgency,
            "priority": priority,
            "service_id": body.get("service_id"),
            "configuration_item_id": body.get("configuration_item_id"),
            "assignment_group": body.get("assignment_group"),
            "assignee": body.get("assignee"),
            "operational_category": body.get("operational_category"),
            "product_category": body.get("product_category"),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO incident.idempotency_keys (tenant_id, key, incident_id, created_at)
            VALUES (:tenant_id, :key, :incident_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "incident_id": incident_id},
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        incident_id=incident_id,
        kind="system",
        visibility="public",
        body="Incident created",
        actor=actor,
        actor_id=actor_id,
    )
    comment = body.get("comment")
    if isinstance(comment, str) and comment.strip():
        _add_activity(
            connection,
            tenant_id=tenant_id,
            incident_id=incident_id,
            kind="comment",
            visibility="public",
            body=comment.strip(),
            actor=actor,
            actor_id=actor_id,
        )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="incident.created",
        resource_type="incident.incidents",
        resource_id=str(incident_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=CREATE_TYPE,
        aggregate_id=incident_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "priority": priority, "state": "new"},
        created_by=actor_id,
    )
    created = get_incident(connection, tenant_id, incident_id)
    assert created is not None
    on_incident_created(
        connection,
        tenant_id=tenant_id,
        incident=created,
        actor=actor,
        correlation_id=correlation_id,
    )
    return created


def update_incident(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    actor: str,
    body: dict[str, Any],
    expected_version: int,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": incident_id},
    ).fetchone()
    if current is None:
        raise LookupError("incident not found")
    if int(current.record_version) != expected_version:
        raise VersionConflict(int(current.record_version))

    impact = canonicalize_impact(body["impact"]) if "impact" in body else current.impact
    urgency = canonicalize_urgency(body["urgency"]) if "urgency" in body else current.urgency
    priority = calculate_priority(impact, urgency)
    actor_id = _actor_id(connection, actor)
    summary = body["summary"] if "summary" in body else current.summary
    if not str(summary).strip():
        raise PriorityError("summary is required")
    connection.execute(
        text(
            """
            UPDATE incident.incidents SET
                summary = :summary,
                description = :description,
                impact = :impact,
                urgency = :urgency,
                priority = :priority,
                service_id = :service_id,
                configuration_item_id = :configuration_item_id,
                assignment_group = :assignment_group,
                assignee = :assignee,
                operational_category = :operational_category,
                product_category = :product_category,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id AND record_version = :version
            """
        ),
        {
            "summary": str(summary).strip(),
            "description": body["description"] if "description" in body else current.description,
            "impact": impact,
            "urgency": urgency,
            "priority": priority,
            "service_id": body["service_id"] if "service_id" in body else current.service_id,
            "configuration_item_id": (
                body["configuration_item_id"]
                if "configuration_item_id" in body
                else current.configuration_item_id
            ),
            "assignment_group": (
                body["assignment_group"] if "assignment_group" in body else current.assignment_group
            ),
            "assignee": body["assignee"] if "assignee" in body else current.assignee,
            "operational_category": (
                body["operational_category"]
                if "operational_category" in body
                else current.operational_category
            ),
            "product_category": (
                body["product_category"] if "product_category" in body else current.product_category
            ),
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": incident_id,
            "version": expected_version,
        },
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        incident_id=incident_id,
        kind="system",
        visibility="public",
        body="Incident updated",
        actor=actor,
        actor_id=actor_id,
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="incident.updated",
        resource_type="incident.incidents",
        resource_id=str(incident_id),
        correlation_id=correlation_id,
        summary=f"Updated {current.display_id}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=UPDATE_TYPE,
        aggregate_id=incident_id,
        correlation_id=correlation_id,
        payload={"display_id": current.display_id, "priority": priority},
        created_by=actor_id,
    )
    updated = get_incident(connection, tenant_id, incident_id)
    assert updated is not None
    return updated


def transition_incident(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    actor: str,
    target: str,
    reason: str | None,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": incident_id},
    ).fetchone()
    if current is None:
        raise LookupError("incident not found")
    validate_transition(current.state, target, reason=reason)
    actor_id = _actor_id(connection, actor)
    pending_reason = reason.strip() if target in PENDING_STATES and reason else None
    resolution = current.resolution
    if target == "resolved" and reason:
        resolution = reason.strip()
    connection.execute(
        text(
            """
            UPDATE incident.incidents SET
                state = :state,
                pending_reason = :pending_reason,
                resolution = :resolution,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "state": target,
            "pending_reason": pending_reason,
            "resolution": resolution,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": incident_id,
        },
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        incident_id=incident_id,
        kind="transition",
        visibility="public",
        body=f"{current.state} → {target}" + (f": {reason.strip()}" if reason else ""),
        actor=actor,
        actor_id=actor_id,
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="incident.transitioned",
        resource_type="incident.incidents",
        resource_id=str(incident_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} {current.state} → {target}",
        created_by=actor_id,
    )
    event_type = UPDATE_TYPE
    if target == "resolved":
        event_type = RESOLVED_TYPE
    elif current.state in {"resolved", "closed"} and target == "investigating":
        event_type = REOPENED_TYPE
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=event_type,
        aggregate_id=incident_id,
        correlation_id=correlation_id,
        payload={"from": current.state, "to": target, "display_id": current.display_id},
        created_by=actor_id,
    )
    updated = get_incident(connection, tenant_id, incident_id)
    assert updated is not None
    on_incident_transitioned(
        connection,
        tenant_id=tenant_id,
        incident=updated,
        previous_state=current.state,
        target=target,
        actor=actor,
        correlation_id=correlation_id,
    )
    return updated


def mark_recovery_review_required(
    connection: Connection,
    tenant_id: UUID,
    incident_id: UUID,
    actor_id: UUID,
) -> None:
    """Flag authorized recovery review. Does not change incident.state."""
    connection.execute(
        text(
            """
            UPDATE incident.incidents
            SET recovery_review_required = true,
                updated_at = now(),
                updated_by = :actor_id
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": incident_id, "actor_id": actor_id},
    )


def mark_queued_investigation(
    connection: Connection,
    tenant_id: UUID,
    incident_id: UUID,
    actor_id: UUID,
) -> None:
    """Flip the automation request flag. Does not change state or record_version."""
    connection.execute(
        text(
            """
            UPDATE incident.incidents
            SET queued_investigation = true,
                updated_at = now(),
                updated_by = :actor_id
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": incident_id, "actor_id": actor_id},
    )


class VersionConflict(Exception):
    def __init__(self, current_version: int) -> None:
        super().__init__("record_version mismatch")
        self.current_version = current_version
