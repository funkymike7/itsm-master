"""Problem writes share a transaction with audit and outbox."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.outbox.service import enqueue
from itsm_api.modules.problems.states import ProblemValidationError, validate_transition

CREATE_TYPE = "problem.created"
ROOT_CAUSE_TYPE = "problem.root_cause_confirmed"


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
            INSERT INTO problem.display_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = problem.display_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"PRB-{int(row.last_value):07d}"


def _json_list(value: Any, *, field: str) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    raise ProblemValidationError(f"{field} must be a list")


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
    problem_id: UUID,
    kind: str,
    visibility: str,
    body: str | None,
    actor: str,
    actor_id: UUID,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO problem.activities (
                id, tenant_id, problem_id, kind, visibility, body, actor,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :problem_id, :kind, :visibility, :body, :actor,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "problem_id": problem_id,
            "kind": kind,
            "visibility": visibility,
            "body": body,
            "actor": actor,
            "actor_id": actor_id,
        },
    )


def _activities(connection: Connection, tenant_id: UUID, problem_id: UUID) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT id, kind, visibility, body, actor, created_at
            FROM problem.activities
            WHERE tenant_id = :tenant_id AND problem_id = :problem_id
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"tenant_id": tenant_id, "problem_id": problem_id},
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
    connection: Connection, tenant_id: UUID, problem_id: UUID
) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT i.id, i.display_id, i.summary, i.state
            FROM problem.incident_links l
            JOIN incident.incidents i
              ON i.tenant_id = l.tenant_id AND i.id = l.incident_id
            WHERE l.tenant_id = :tenant_id AND l.problem_id = :problem_id
            ORDER BY i.id ASC
            """
        ),
        {"tenant_id": tenant_id, "problem_id": problem_id},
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
        "source": row.source,
        "summary": row.summary,
        "description": row.description,
        "state": row.state,
        "service_id": row.service_id,
        "configuration_item_id": row.configuration_item_id,
        "evidence": _load(row.evidence),
        "hypotheses": _load(row.hypotheses),
        "confirmed_cause": row.confirmed_cause,
        "workaround": row.workaround,
        "recurrence_count": int(row.recurrence_count),
        "linked_changes": [],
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
    SELECT id, tenant_id, display_id, source, summary, description, state,
           service_id, configuration_item_id, evidence, hypotheses,
           confirmed_cause, workaround, recurrence_count,
           created_at, updated_at, record_version
    FROM problem.problems
"""


def get_problem(
    connection: Connection, tenant_id: UUID, problem_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": problem_id},
    ).fetchone()
    if row is None:
        return None
    return to_payload(
        row,
        activities=_activities(connection, tenant_id, problem_id),
        linked_incidents=_linked_incidents(connection, tenant_id, problem_id),
    )


def list_problems(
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
            SELECT problem_id FROM problem.idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_problem(connection, tenant_id, row.problem_id)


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
    problem_id: UUID,
    incident_id: UUID,
    actor: str,
    actor_id: UUID,
    correlation_id: UUID | None,
) -> bool:
    _require_incident(connection, tenant_id, incident_id)
    inserted = connection.execute(
        text(
            """
            INSERT INTO problem.incident_links (
                tenant_id, problem_id, incident_id, created_at, created_by
            )
            VALUES (:tenant_id, :problem_id, :incident_id, now(), :actor_id)
            ON CONFLICT DO NOTHING
            """
        ),
        {
            "tenant_id": tenant_id,
            "problem_id": problem_id,
            "incident_id": incident_id,
            "actor_id": actor_id,
        },
    )
    if inserted.rowcount == 0:
        return False
    connection.execute(
        text(
            """
            UPDATE problem.problems
            SET recurrence_count = recurrence_count + 1,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": problem_id, "actor_id": actor_id},
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        problem_id=problem_id,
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
        action="problem.linked",
        resource_type="problem.problems",
        resource_id=str(problem_id),
        correlation_id=correlation_id,
        summary=f"Linked incident {incident_id}",
        created_by=actor_id,
    )
    return True


def create_problem(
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
        raise ProblemValidationError("summary is required")
    source = str(body.get("source") or "user").strip() or "user"
    evidence = _json_list(body.get("evidence"), field="evidence")
    hypotheses = _json_list(body.get("hypotheses"), field="hypotheses")
    incident_ids_raw = _json_list(body.get("incident_ids"), field="incident_ids")
    incident_ids: list[UUID] = []
    for raw in incident_ids_raw:
        try:
            incident_ids.append(UUID(str(raw)))
        except ValueError as exc:
            raise ProblemValidationError("incident_ids must be UUIDs") from exc
    actor_id = _actor_id(connection, actor)
    problem_id = uuid4()
    display_id = _next_display_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO problem.problems (
                id, tenant_id, display_id, source, summary, description, state,
                service_id, configuration_item_id, evidence, hypotheses,
                confirmed_cause, workaround, recurrence_count,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :source, :summary, :description,
                'identified', :service_id, :configuration_item_id,
                CAST(:evidence AS jsonb), CAST(:hypotheses AS jsonb),
                :confirmed_cause, :workaround, 0,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": problem_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "source": source,
            "summary": summary,
            "description": body.get("description"),
            "service_id": body.get("service_id"),
            "configuration_item_id": body.get("configuration_item_id"),
            "evidence": _dump(evidence),
            "hypotheses": _dump(hypotheses),
            "confirmed_cause": body.get("confirmed_cause"),
            "workaround": body.get("workaround"),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO problem.idempotency_keys (tenant_id, key, problem_id, created_at)
            VALUES (:tenant_id, :key, :problem_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "problem_id": problem_id},
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        problem_id=problem_id,
        kind="system",
        visibility="public",
        body="Problem created",
        actor=actor,
        actor_id=actor_id,
    )
    for incident_id in incident_ids:
        _link_incident(
            connection,
            tenant_id=tenant_id,
            problem_id=problem_id,
            incident_id=incident_id,
            actor=actor,
            actor_id=actor_id,
            correlation_id=correlation_id,
        )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="problem.created",
        resource_type="problem.problems",
        resource_id=str(problem_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=CREATE_TYPE,
        aggregate_id=problem_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "state": "identified"},
        created_by=actor_id,
    )
    created = get_problem(connection, tenant_id, problem_id)
    assert created is not None
    return created


def update_problem(
    connection: Connection,
    *,
    tenant_id: UUID,
    problem_id: UUID,
    actor: str,
    body: dict[str, Any],
    expected_version: int,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": problem_id},
    ).fetchone()
    if current is None:
        raise LookupError("problem not found")
    if int(current.record_version) != expected_version:
        raise VersionConflict(int(current.record_version))

    summary = body["summary"] if "summary" in body else current.summary
    if not str(summary).strip():
        raise ProblemValidationError("summary is required")
    evidence = (
        _json_list(body["evidence"], field="evidence")
        if "evidence" in body
        else _load(current.evidence)
    )
    hypotheses = (
        _json_list(body["hypotheses"], field="hypotheses")
        if "hypotheses" in body
        else _load(current.hypotheses)
    )
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE problem.problems SET
                summary = :summary,
                description = :description,
                service_id = :service_id,
                configuration_item_id = :configuration_item_id,
                evidence = CAST(:evidence AS jsonb),
                hypotheses = CAST(:hypotheses AS jsonb),
                confirmed_cause = :confirmed_cause,
                workaround = :workaround,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id AND record_version = :version
            """
        ),
        {
            "summary": str(summary).strip(),
            "description": body["description"] if "description" in body else current.description,
            "service_id": body["service_id"] if "service_id" in body else current.service_id,
            "configuration_item_id": (
                body["configuration_item_id"]
                if "configuration_item_id" in body
                else current.configuration_item_id
            ),
            "evidence": _dump(evidence),
            "hypotheses": _dump(hypotheses),
            "confirmed_cause": (
                body["confirmed_cause"] if "confirmed_cause" in body else current.confirmed_cause
            ),
            "workaround": body["workaround"] if "workaround" in body else current.workaround,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": problem_id,
            "version": expected_version,
        },
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        problem_id=problem_id,
        kind="system",
        visibility="public",
        body="Problem updated",
        actor=actor,
        actor_id=actor_id,
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="problem.updated",
        resource_type="problem.problems",
        resource_id=str(problem_id),
        correlation_id=correlation_id,
        summary=f"Updated {current.display_id}",
        created_by=actor_id,
    )
    updated = get_problem(connection, tenant_id, problem_id)
    assert updated is not None
    return updated


def transition_problem(
    connection: Connection,
    *,
    tenant_id: UUID,
    problem_id: UUID,
    actor: str,
    target: str,
    reason: str | None,
    confirmed_cause: str | None,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": problem_id},
    ).fetchone()
    if current is None:
        raise LookupError("problem not found")
    cause = confirmed_cause or current.confirmed_cause
    validate_transition(current.state, target, reason=reason, confirmed_cause=cause)
    actor_id = _actor_id(connection, actor)
    stored_cause = current.confirmed_cause
    if target == "known_error" and cause:
        stored_cause = str(cause).strip()
    connection.execute(
        text(
            """
            UPDATE problem.problems SET
                state = :state,
                confirmed_cause = :confirmed_cause,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "state": target,
            "confirmed_cause": stored_cause,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": problem_id,
        },
    )
    _add_activity(
        connection,
        tenant_id=tenant_id,
        problem_id=problem_id,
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
        action="problem.transitioned",
        resource_type="problem.problems",
        resource_id=str(problem_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} {current.state} → {target}",
        created_by=actor_id,
    )
    if target == "known_error":
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=ROOT_CAUSE_TYPE,
            aggregate_id=problem_id,
            correlation_id=correlation_id,
            payload={"from": current.state, "to": target, "display_id": current.display_id},
            created_by=actor_id,
        )
    updated = get_problem(connection, tenant_id, problem_id)
    assert updated is not None
    return updated


def link_incident(
    connection: Connection,
    *,
    tenant_id: UUID,
    problem_id: UUID,
    incident_id: UUID,
    actor: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": problem_id},
    ).fetchone()
    if current is None:
        raise LookupError("problem not found")
    actor_id = _actor_id(connection, actor)
    linked = _link_incident(
        connection,
        tenant_id=tenant_id,
        problem_id=problem_id,
        incident_id=incident_id,
        actor=actor,
        actor_id=actor_id,
        correlation_id=correlation_id,
    )
    if not linked:
        raise DuplicateLinkError()
    updated = get_problem(connection, tenant_id, problem_id)
    assert updated is not None
    return updated


class VersionConflict(Exception):
    def __init__(self, current_version: int) -> None:
        super().__init__("record_version mismatch")
        self.current_version = current_version


class DuplicateLinkError(Exception):
    """Incident is already linked to this problem."""
