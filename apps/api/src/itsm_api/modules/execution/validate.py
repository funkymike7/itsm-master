"""Independent G9 recovery validation. Not the runner job status."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.execution.runner import validate_lab
from itsm_api.modules.execution.types import (
    VALIDATION_FAILED,
    VALIDATION_RECORDED,
    AuditUnavailableError,
    ExecutionValidationError,
    IdentityUnavailableError,
    MissingExecutionError,
    SelfValidationError,
)
from itsm_api.modules.incidents.service import mark_recovery_review_required
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue

_VAL_SELECT = """
    SELECT v.id, v.tenant_id, v.display_id, v.execution_id, v.validator_subject,
           v.recovered, v.observations, v.recovery_review_required,
           v.rollback_attempted, v.created_at, v.updated_at, v.record_version
    FROM automation.validations v
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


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


def _audit_or_unavailable(**kwargs: Any) -> None:
    try:
        record_event(**kwargs)
    except (AuditWriteError, OutboxWriteError) as exc:
        raise AuditUnavailableError("audit insert failed") from exc


def validation_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "execution_id": str(row.execution_id),
        "validator_subject": row.validator_subject,
        "recovered": bool(row.recovered),
        "observations": _load(row.observations) or {},
        "recovery_review_required": bool(row.recovery_review_required),
        "rollback_attempted": bool(row.rollback_attempted),
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def list_validations(
    connection: Connection, tenant_id: UUID, execution_id: UUID
) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            _VAL_SELECT
            + """
            WHERE v.tenant_id = :tenant_id AND v.execution_id = :execution_id
            ORDER BY v.created_at ASC, v.id ASC
            """
        ),
        {"tenant_id": tenant_id, "execution_id": execution_id},
    ).fetchall()
    return [validation_payload(row) for row in rows]


def find_validation_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT validation_id FROM automation.validation_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    loaded = connection.execute(
        text(_VAL_SELECT + " WHERE v.tenant_id = :tenant_id AND v.id = :id"),
        {"tenant_id": tenant_id, "id": row.validation_id},
    ).fetchone()
    if loaded is None:
        return None
    return validation_payload(loaded)


def _next_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO automation.validation_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = automation.validation_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"VAL-{int(row.last_value):07d}"


def create_validation(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    execution_id: UUID,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    if not (actor or "").strip():
        raise IdentityUnavailableError("identity context is missing")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    execution = connection.execute(
        text(
            """
            SELECT id, display_id, executor_subject, target_id, incident_id,
                   revision_id, state, created_by
            FROM automation.executions
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": execution_id},
    ).fetchone()
    if execution is None:
        raise MissingExecutionError("execution was not found")
    if execution.state not in {"completed", "validation_failed"}:
        raise ExecutionValidationError("execution is not ready for independent validation")
    executor = str(execution.executor_subject or "")
    if actor == executor:
        raise SelfValidationError("executor cannot validate their own execution")
    actor_id = _actor_id(connection, actor)
    outcome = validate_lab(tenant_id=tenant_id, target_id=str(execution.target_id))
    recovered = bool(outcome["recovered"])
    rollback_requested = payload.get("request_rollback") is True
    rollback_attempted = False
    if rollback_requested:
        revision = connection.execute(
            text(
                """
                SELECT rollback_applicability FROM automation.revisions
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": execution.revision_id},
        ).fetchone()
        applicability = str(revision.rollback_applicability) if revision is not None else ""
        if applicability == "applicable":
            rollback_attempted = True
    recovery_review = not recovered
    validation_id = uuid4()
    display_id = _next_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO automation.validations (
                id, tenant_id, display_id, execution_id, validator_subject,
                recovered, observations, recovery_review_required, rollback_attempted,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :execution_id, :validator,
                :recovered, CAST(:observations AS jsonb), :recovery_review,
                :rollback_attempted, now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": validation_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "execution_id": execution_id,
            "validator": actor,
            "recovered": recovered,
            "observations": json.dumps(outcome),
            "recovery_review": recovery_review,
            "rollback_attempted": rollback_attempted,
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO automation.validation_idempotency_keys (
                    tenant_id, key, validation_id, created_at
                )
                VALUES (:tenant_id, :key, :validation_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "validation_id": validation_id,
            },
        )
    event_type = VALIDATION_RECORDED if recovered else VALIDATION_FAILED
    if not recovered:
        connection.execute(
            text(
                """
                UPDATE automation.executions
                SET state = 'validation_failed', error_code = 'validation_failed',
                    updated_at = now(), updated_by = :actor_id,
                    record_version = record_version + 1
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"actor_id": actor_id, "tenant_id": tenant_id, "id": execution_id},
        )
        if execution.incident_id is not None:
            mark_recovery_review_required(
                connection, tenant_id, execution.incident_id, actor_id
            )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="execution.validated" if recovered else "execution.validation_failed",
        resource_type="automation.validations",
        resource_id=str(validation_id),
        correlation_id=correlation_id,
        summary=f"{display_id} recovered={recovered}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_id=execution_id,
            correlation_id=correlation_id,
            payload={
                "display_id": display_id,
                "recovered": recovered,
                "recovery_review_required": recovery_review,
            },
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = connection.execute(
        text(_VAL_SELECT + " WHERE v.tenant_id = :tenant_id AND v.id = :id"),
        {"tenant_id": tenant_id, "id": validation_id},
    ).fetchone()
    assert loaded is not None
    return validation_payload(loaded)
