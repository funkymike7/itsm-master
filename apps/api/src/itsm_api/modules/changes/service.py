"""Change writes share a transaction with audit and outbox."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.changes.states import (
    IMPACT_VALUES,
    RISK_VALUES,
    URGENCY_VALUES,
    ChangeValidationError,
    canonicalize_enum,
    canonicalize_type,
    validate_transition,
)
from itsm_api.modules.outbox.service import enqueue

CREATE_TYPE = "change.created"
APPROVED_TYPE = "change.approved"
COMPLETED_TYPE = "change.completed"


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
            INSERT INTO change.display_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = change.display_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"CHG-{int(row.last_value):07d}"


def _json_list(value: Any, *, field: str) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    raise ChangeValidationError(f"{field} must be a list")


def _dump(value: list[Any]) -> str:
    return json.dumps(value)


def _load(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    return list(value)


def _add_activity(
    connection: Connection,
    *,
    tenant_id: UUID,
    change_id: UUID,
    kind: str,
    visibility: str,
    body: str | None,
    actor: str,
    actor_id: UUID,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO change.activities (
                id, tenant_id, change_id, kind, visibility, body, actor,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :change_id, :kind, :visibility, :body, :actor,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "change_id": change_id,
            "kind": kind,
            "visibility": visibility,
            "body": body,
            "actor": actor,
            "actor_id": actor_id,
        },
    )


def _activities(connection: Connection, tenant_id: UUID, change_id: UUID) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT id, kind, visibility, body, actor, created_at
            FROM change.activities
            WHERE tenant_id = :tenant_id AND change_id = :change_id
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"tenant_id": tenant_id, "change_id": change_id},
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


def _linked_incidents(
    connection: Connection, tenant_id: UUID, change_id: UUID
) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT i.id, i.display_id, i.summary, i.state
            FROM change.incident_links l
            JOIN incident.incidents i
              ON i.tenant_id = l.tenant_id AND i.id = l.incident_id
            WHERE l.tenant_id = :tenant_id AND l.change_id = :change_id
            ORDER BY i.id ASC
            """
        ),
        {"tenant_id": tenant_id, "change_id": change_id},
    ).fetchall()
    return [
        {
            "id": str(row.id),
            "display_id": row.display_id,
            "summary": row.summary,
            "state": row.state,
        }
        for row in rows
    ]


def to_payload(
    row: Any,
    *,
    activities: list[dict[str, Any]] | None = None,
    linked_incidents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    payload = {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "change_type": row.change_type,
        "summary": row.summary,
        "description": row.description,
        "state": row.state,
        "risk": row.risk,
        "impact": row.impact,
        "urgency": row.urgency,
        "change_model": row.change_model,
        "service_id": row.service_id,
        "affected_services": _load(row.affected_services),
        "affected_cis": _load(row.affected_cis),
        "window_start": row.window_start.isoformat() if row.window_start else None,
        "window_end": row.window_end.isoformat() if row.window_end else None,
        "conflict_check_status": row.conflict_check_status,
        "implementation_plan": row.implementation_plan,
        "test_plan": row.test_plan,
        "recovery_plan": row.recovery_plan,
        "authorization_kind": row.authorization_kind,
        "authorized_by": row.authorized_by,
        "authorized_at": row.authorized_at.isoformat() if row.authorized_at else None,
        "post_implementation_review": row.post_implementation_review,
        "record_version": int(row.record_version),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }
    if activities is not None:
        payload["activities"] = activities
    if linked_incidents is not None:
        payload["linked_incidents"] = linked_incidents
    return payload


_SELECT = """
    SELECT id, tenant_id, display_id, change_type, summary, description, state,
           risk, impact, urgency, change_model, service_id,
           affected_services, affected_cis, window_start, window_end,
           conflict_check_status, implementation_plan, test_plan, recovery_plan,
           authorization_kind, authorized_by, authorized_at,
           post_implementation_review, created_at, updated_at, record_version
    FROM change.changes
"""


def get_change(
    connection: Connection, tenant_id: UUID, change_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": change_id},
    ).fetchone()
    if row is None:
        return None
    return to_payload(
        row,
        activities=_activities(connection, tenant_id, change_id),
        linked_incidents=_linked_incidents(connection, tenant_id, change_id),
    )


def list_changes(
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
            SELECT change_id FROM change.idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_change(connection, tenant_id, row.change_id)


def _require_incident(connection: Connection, tenant_id: UUID, incident_id: UUID) -> None:
    row = connection.execute(
        text(
            """
            SELECT id FROM incident.incidents
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": incident_id},
    ).fetchone()
    if row is None:
        raise LookupError("incident not found")


def _link_incident(
    connection: Connection,
    *,
    tenant_id: UUID,
    change_id: UUID,
    incident_id: UUID,
    actor: str,
    actor_id: UUID,
    correlation_id: UUID | None,
) -> bool:
    _require_incident(connection, tenant_id, incident_id)
    inserted = connection.execute(
        text(
            """
            INSERT INTO change.incident_links (
                tenant_id, change_id, incident_id, created_at, created_by
            )
            VALUES (:tenant_id, :change_id, :incident_id, now(), :actor_id)
            ON CONFLICT DO NOTHING
            """
        ),
        {
            "tenant_id": tenant_id,
            "change_id": change_id,
            "incident_id": incident_id,
            "actor_id": actor_id,
        },
    )
    if inserted.rowcount == 0:
        return False
    _add_activity(
        connection,
        tenant_id=tenant_id,
        change_id=change_id,
        kind="link",
        visibility="public",
        body=f"Linked incident {incident_id}",
        actor=actor,
        actor_id=actor_id,
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="change.linked",
        resource_type="change.changes",
        resource_id=str(change_id),
        correlation_id=correlation_id,
        summary=f"Linked incident {incident_id}",
        created_by=actor_id,
    )
    return True


def create_change(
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

    summary = str(body.get("summary") or "").strip()
    if not summary:
        raise ChangeValidationError("summary is required")
    change_type = canonicalize_type(body.get("change_type"))
    change_model = body.get("change_model")
    if change_type == "standard" and not (change_model and str(change_model).strip()):
        raise ChangeValidationError("standard changes require a documented change_model")
    risk = canonicalize_enum(body.get("risk"), field="risk", allowed=RISK_VALUES) or "medium"
    impact = (
        canonicalize_enum(body.get("impact"), field="impact", allowed=IMPACT_VALUES) or "medium"
    )
    urgency = (
        canonicalize_enum(body.get("urgency"), field="urgency", allowed=URGENCY_VALUES) or "medium"
    )
    incident_ids_raw = _json_list(body.get("incident_ids"), field="incident_ids")
    incident_ids: list[UUID] = []
    for raw in incident_ids_raw:
        try:
            incident_ids.append(UUID(str(raw)))
        except ValueError as exc:
            raise ChangeValidationError("incident_ids must be UUIDs") from exc
    actor_id = _actor_id(connection, actor)
    change_id = uuid4()
    display_id = _next_display_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO change.changes (
                id, tenant_id, display_id, change_type, summary, description, state,
                risk, impact, urgency, change_model, service_id,
                affected_services, affected_cis, window_start, window_end,
                conflict_check_status, implementation_plan, test_plan, recovery_plan,
                authorization_kind, authorized_by, authorized_at,
                post_implementation_review,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :change_type, :summary, :description,
                'draft', :risk, :impact, :urgency, :change_model, :service_id,
                CAST(:affected_services AS jsonb), CAST(:affected_cis AS jsonb),
                :window_start, :window_end, :conflict_check_status,
                :implementation_plan, :test_plan, :recovery_plan,
                NULL, NULL, NULL, NULL,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": change_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "change_type": change_type,
            "summary": summary,
            "description": body.get("description"),
            "risk": risk,
            "impact": impact,
            "urgency": urgency,
            "change_model": str(change_model).strip() if change_model else None,
            "service_id": body.get("service_id"),
            "affected_services": _dump(
                _json_list(body.get("affected_services"), field="affected_services")
            ),
            "affected_cis": _dump(_json_list(body.get("affected_cis"), field="affected_cis")),
            "window_start": body.get("window_start"),
            "window_end": body.get("window_end"),
            "conflict_check_status": body.get("conflict_check_status") or "not_run",
            "implementation_plan": body.get("implementation_plan"),
            "test_plan": body.get("test_plan"),
            "recovery_plan": body.get("recovery_plan"),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO change.idempotency_keys (tenant_id, key, change_id, created_at)
            VALUES (:tenant_id, :key, :change_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "change_id": change_id},
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        change_id=change_id,
        kind="system",
        visibility="public",
        body="Change created",
        actor=actor,
        actor_id=actor_id,
    )
    for incident_id in incident_ids:
        _link_incident(
            connection,
            tenant_id=tenant_id,
            change_id=change_id,
            incident_id=incident_id,
            actor=actor,
            actor_id=actor_id,
            correlation_id=correlation_id,
        )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="change.created",
        resource_type="change.changes",
        resource_id=str(change_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=CREATE_TYPE,
        aggregate_id=change_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "change_type": change_type, "state": "draft"},
        created_by=actor_id,
    )
    created = get_change(connection, tenant_id, change_id)
    assert created is not None
    return created


def update_change(
    connection: Connection,
    *,
    tenant_id: UUID,
    change_id: UUID,
    actor: str,
    body: dict[str, Any],
    expected_version: int,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": change_id},
    ).fetchone()
    if current is None:
        raise LookupError("change not found")
    if int(current.record_version) != expected_version:
        raise VersionConflict(int(current.record_version))

    summary = body["summary"] if "summary" in body else current.summary
    if not str(summary).strip():
        raise ChangeValidationError("summary is required")
    actor_id = _actor_id(connection, actor)
    risk = (
        canonicalize_enum(body["risk"], field="risk", allowed=RISK_VALUES)
        if "risk" in body
        else current.risk
    )
    impact = (
        canonicalize_enum(body["impact"], field="impact", allowed=IMPACT_VALUES)
        if "impact" in body
        else current.impact
    )
    urgency = (
        canonicalize_enum(body["urgency"], field="urgency", allowed=URGENCY_VALUES)
        if "urgency" in body
        else current.urgency
    )
    services = (
        _json_list(body["affected_services"], field="affected_services")
        if "affected_services" in body
        else _load(current.affected_services)
    )
    cis = (
        _json_list(body["affected_cis"], field="affected_cis")
        if "affected_cis" in body
        else _load(current.affected_cis)
    )
    connection.execute(
        text(
            """
            UPDATE change.changes SET
                summary = :summary,
                description = :description,
                risk = :risk,
                impact = :impact,
                urgency = :urgency,
                change_model = :change_model,
                service_id = :service_id,
                affected_services = CAST(:affected_services AS jsonb),
                affected_cis = CAST(:affected_cis AS jsonb),
                window_start = :window_start,
                window_end = :window_end,
                conflict_check_status = :conflict_check_status,
                implementation_plan = :implementation_plan,
                test_plan = :test_plan,
                recovery_plan = :recovery_plan,
                post_implementation_review = :post_implementation_review,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id AND record_version = :version
            """
        ),
        {
            "summary": str(summary).strip(),
            "description": body["description"] if "description" in body else current.description,
            "risk": risk,
            "impact": impact,
            "urgency": urgency,
            "change_model": (
                body["change_model"] if "change_model" in body else current.change_model
            ),
            "service_id": body["service_id"] if "service_id" in body else current.service_id,
            "affected_services": _dump(services),
            "affected_cis": _dump(cis),
            "window_start": (
                body["window_start"] if "window_start" in body else current.window_start
            ),
            "window_end": body["window_end"] if "window_end" in body else current.window_end,
            "conflict_check_status": (
                body["conflict_check_status"]
                if "conflict_check_status" in body
                else current.conflict_check_status
            ),
            "implementation_plan": (
                body["implementation_plan"]
                if "implementation_plan" in body
                else current.implementation_plan
            ),
            "test_plan": body["test_plan"] if "test_plan" in body else current.test_plan,
            "recovery_plan": (
                body["recovery_plan"] if "recovery_plan" in body else current.recovery_plan
            ),
            "post_implementation_review": (
                body["post_implementation_review"]
                if "post_implementation_review" in body
                else current.post_implementation_review
            ),
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": change_id,
            "version": expected_version,
        },
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        change_id=change_id,
        kind="system",
        visibility="public",
        body="Change updated",
        actor=actor,
        actor_id=actor_id,
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="change.updated",
        resource_type="change.changes",
        resource_id=str(change_id),
        correlation_id=correlation_id,
        summary=f"Updated {current.display_id}",
        created_by=actor_id,
    )
    updated = get_change(connection, tenant_id, change_id)
    assert updated is not None
    return updated


def transition_change(
    connection: Connection,
    *,
    tenant_id: UUID,
    change_id: UUID,
    actor: str,
    target: str,
    reason: str | None,
    review: str | None,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": change_id},
    ).fetchone()
    if current is None:
        raise LookupError("change not found")
    validate_transition(
        current.state,
        target,
        change_type=current.change_type,
        change_model=current.change_model,
        reason=reason,
        review=review or current.post_implementation_review,
    )
    actor_id = _actor_id(connection, actor)
    authorization_kind = current.authorization_kind
    authorized_by = current.authorized_by
    authorized_at_sql = "authorized_at"
    if target == "authorized":
        authorization_kind = (
            "preauthorized_model" if current.state == "assessed" else "approved"
        )
        authorized_by = actor
        authorized_at_sql = "now()"
    pir = current.post_implementation_review
    if target == "reviewed" and review:
        pir = review.strip()
    connection.execute(
        text(
            f"""
            UPDATE change.changes SET
                state = :state,
                authorization_kind = :authorization_kind,
                authorized_by = :authorized_by,
                authorized_at = {authorized_at_sql},
                post_implementation_review = :pir,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "state": target,
            "authorization_kind": authorization_kind,
            "authorized_by": authorized_by,
            "pir": pir,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": change_id,
        },
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        change_id=change_id,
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
        action="change.transitioned",
        resource_type="change.changes",
        resource_id=str(change_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} {current.state} → {target}",
        created_by=actor_id,
    )
    event_type = None
    if target == "authorized":
        event_type = APPROVED_TYPE
    elif target == "completed":
        event_type = COMPLETED_TYPE
    if event_type:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_id=change_id,
            correlation_id=correlation_id,
            payload={
                "from": current.state,
                "to": target,
                "display_id": current.display_id,
                "change_type": current.change_type,
                "authorization_kind": authorization_kind,
            },
            created_by=actor_id,
        )
    updated = get_change(connection, tenant_id, change_id)
    assert updated is not None
    return updated


def link_incident(
    connection: Connection,
    *,
    tenant_id: UUID,
    change_id: UUID,
    incident_id: UUID,
    actor: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": change_id},
    ).fetchone()
    if current is None:
        raise LookupError("change not found")
    actor_id = _actor_id(connection, actor)
    linked = _link_incident(
        connection,
        tenant_id=tenant_id,
        change_id=change_id,
        incident_id=incident_id,
        actor=actor,
        actor_id=actor_id,
        correlation_id=correlation_id,
    )
    if not linked:
        raise DuplicateLinkError()
    updated = get_change(connection, tenant_id, change_id)
    assert updated is not None
    return updated


class VersionConflict(Exception):
    def __init__(self, current_version: int) -> None:
        super().__init__("record_version mismatch")
        self.current_version = current_version


class DuplicateLinkError(Exception):
    """Incident is already linked to this change."""
