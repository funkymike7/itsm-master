"""Improvement register writes share a transaction with audit and outbox."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.improvement.types import (
    LINK_KINDS,
    OPENED,
    STATES,
    TRANSITIONED,
    TRANSITIONS,
    VERIFIED,
    AuditUnavailableError,
    IdentityUnavailableError,
    ImprovementValidationError,
    TransitionError,
)
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue

_SELECT = """
    SELECT id, tenant_id, display_id, summary, state, owner,
           incident_id, pir_id, problem_id, change_id, release_id,
           expected_benefit_value, expected_benefit_unit,
           measured_benefit_value, measured_benefit_unit, notes,
           created_at, updated_at, record_version
    FROM reporting.improvements
"""

_LINK_KIND_MAP = {
    "incident_id": "incident",
    "pir_id": "pir",
    "problem_id": "problem",
    "change_id": "change",
    "release_id": "release",
}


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


def _benefit(value: Any, unit: Any) -> dict[str, Any] | None:
    if value is None and not unit:
        return None
    return {"value": float(value) if value is not None else None, "unit": unit}


def _parse_benefit(raw: Any, field: str) -> tuple[float | None, str | None]:
    if raw is None or raw == "":
        return None, None
    if not isinstance(raw, dict):
        raise ImprovementValidationError(f"{field} must be an object with value and unit")
    unit = str(raw.get("unit") or "").strip()
    number = raw.get("value")
    if number is None or not unit:
        raise ImprovementValidationError(f"{field} requires a numeric value and unit text")
    try:
        parsed = float(number)
    except (TypeError, ValueError) as exc:
        raise ImprovementValidationError(f"{field} value must be numeric") from exc
    if parsed != parsed or parsed in {float("inf"), float("-inf")}:
        raise ImprovementValidationError(f"{field} value must be finite")
    return parsed, unit


def _parse_uuid(raw: Any, field: str) -> UUID | None:
    if raw is None or raw == "":
        return None
    try:
        return UUID(str(raw))
    except ValueError as exc:
        raise ImprovementValidationError(f"{field} must be a UUID") from exc


def _require_link(connection: Connection, field: str, rec_id: UUID | None) -> UUID | None:
    if rec_id is None:
        return None
    kind = _LINK_KIND_MAP[field]
    row = connection.execute(
        text("SELECT reporting.linked_record_visibility(:kind, :id)"),
        {"kind": kind, "id": rec_id},
    ).fetchone()
    visibility = None if row is None else row[0]
    if visibility == "this_tenant":
        return rec_id
    if visibility == "other_tenant":
        raise LookupError(f"{field} was not found")
    raise ImprovementValidationError(f"{field} was not found")


def improvement_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "summary": row.summary,
        "state": row.state,
        "owner": row.owner,
        "incident_id": str(row.incident_id) if row.incident_id else None,
        "pir_id": str(row.pir_id) if row.pir_id else None,
        "problem_id": str(row.problem_id) if row.problem_id else None,
        "change_id": str(row.change_id) if row.change_id else None,
        "release_id": str(row.release_id) if row.release_id else None,
        "expected_benefit": _benefit(row.expected_benefit_value, row.expected_benefit_unit),
        "measured_benefit": _benefit(row.measured_benefit_value, row.measured_benefit_unit),
        "notes": row.notes,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def find_idempotency(connection: Connection, tenant_id: UUID, key: str) -> UUID | None:
    row = connection.execute(
        text(
            """
            SELECT resource_id FROM reporting.improvement_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    return None if row is None else row.resource_id


def get_improvement(
    connection: Connection, tenant_id: UUID, improvement_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": improvement_id},
    ).fetchone()
    if row is None:
        return None
    return improvement_payload(row)


def list_improvements(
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


def _next_display_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO reporting.improvement_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = reporting.improvement_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"IMP-{int(row.last_value):07d}"


def create_improvement(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    summary = str(payload.get("summary") or "").strip()
    if not summary:
        raise ImprovementValidationError("summary is required")
    state = str(payload.get("state") or "identified").strip()
    if state not in STATES:
        raise ImprovementValidationError("state is not a supported improvement state")
    expected_value, expected_unit = _parse_benefit(
        payload.get("expected_benefit"), "expected_benefit"
    )
    measured_value, measured_unit = _parse_benefit(
        payload.get("measured_benefit"), "measured_benefit"
    )
    if measured_value is not None and state not in {"verified", "closed"}:
        raise ImprovementValidationError(
            "measured_benefit is only recorded when verified or closed"
        )
    links: dict[str, UUID | None] = {}
    for field in LINK_KINDS:
        links[field] = _require_link(connection, field, _parse_uuid(payload.get(field), field))
    actor_id = _actor_id(connection, actor)
    improvement_id = uuid4()
    display = _next_display_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO reporting.improvements (
                id, tenant_id, display_id, summary, state, owner,
                incident_id, pir_id, problem_id, change_id, release_id,
                expected_benefit_value, expected_benefit_unit,
                measured_benefit_value, measured_benefit_unit, notes,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :summary, :state, :owner,
                :incident_id, :pir_id, :problem_id, :change_id, :release_id,
                :expected_value, :expected_unit,
                :measured_value, :measured_unit, :notes,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": improvement_id,
            "tenant_id": tenant_id,
            "display_id": display,
            "summary": summary,
            "state": state,
            "owner": str(payload.get("owner") or "").strip() or None,
            "incident_id": links["incident_id"],
            "pir_id": links["pir_id"],
            "problem_id": links["problem_id"],
            "change_id": links["change_id"],
            "release_id": links["release_id"],
            "expected_value": expected_value,
            "expected_unit": expected_unit,
            "measured_value": measured_value,
            "measured_unit": measured_unit,
            "notes": str(payload.get("notes") or "").strip() or None,
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO reporting.improvement_idempotency_keys (
                    tenant_id, key, resource_id, created_at
                )
                VALUES (:tenant_id, :key, :resource_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "resource_id": improvement_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="improvement.opened",
        resource_type="reporting.improvements",
        resource_id=str(improvement_id),
        correlation_id=correlation_id,
        summary=f"{display} state={state}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=OPENED,
            aggregate_id=improvement_id,
            correlation_id=correlation_id,
            payload={"display_id": display, "state": state},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_improvement(connection, tenant_id, improvement_id)
    assert loaded is not None
    return loaded


def transition_improvement(
    connection: Connection,
    *,
    tenant_id: UUID,
    improvement_id: UUID,
    actor: str,
    body: dict[str, Any],
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": improvement_id},
    ).fetchone()
    if current is None:
        raise LookupError("improvement was not found")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    target = str(payload.get("state") or "").strip()
    allowed = TRANSITIONS.get(current.state, frozenset())
    if target not in STATES:
        raise ImprovementValidationError("state is not a supported improvement state")
    if target not in allowed:
        raise TransitionError(f"cannot transition from {current.state} to {target}")
    measured_value = current.measured_benefit_value
    measured_unit = current.measured_benefit_unit
    if "measured_benefit" in payload:
        measured_value, measured_unit = _parse_benefit(
            payload.get("measured_benefit"), "measured_benefit"
        )
    if target == "verified" and measured_value is None:
        raise ImprovementValidationError("measured_benefit is required to verify")
    actor_id = _actor_id(connection, actor)
    updated = connection.execute(
        text(
            """
            UPDATE reporting.improvements
            SET state = :state,
                measured_benefit_value = :measured_value,
                measured_benefit_unit = :measured_unit,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            RETURNING id
            """
        ),
        {
            "state": target,
            "measured_value": measured_value,
            "measured_unit": measured_unit,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": improvement_id,
        },
    ).fetchone()
    if updated is None:
        raise LookupError("improvement was not found")
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="improvement.transitioned",
        resource_type="reporting.improvements",
        resource_id=str(improvement_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} {current.state}->{target}",
        created_by=actor_id,
    )
    event_type = VERIFIED if target == "verified" else TRANSITIONED
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_id=improvement_id,
            correlation_id=correlation_id,
            payload={
                "display_id": current.display_id,
                "from": current.state,
                "to": target,
            },
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_improvement(connection, tenant_id, improvement_id)
    assert loaded is not None
    return loaded
