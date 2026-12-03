"""Release and deployment records. Mutated is always false. Execute unchanged."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue
from itsm_api.modules.releases.types import (
    COMPLETED,
    CREATED,
    DEPLOYMENT_RECORDED,
    DEPLOYMENT_STATUSES,
    ENVIRONMENTS,
    STATES,
    TRANSITIONS,
    AuditUnavailableError,
    IdentityUnavailableError,
    ReleaseValidationError,
    TransitionError,
    validate_target_ref,
)

_RELEASE_SELECT = """
    SELECT id, tenant_id, display_id, summary, state, environment, change_id,
           window_start, window_end, notes, created_at, updated_at, record_version
    FROM change.releases
"""

_DEPLOY_SELECT = """
    SELECT id, tenant_id, release_id, display_id, target_ref, status, mutated,
           notes, created_at, updated_at, record_version
    FROM change.deployments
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


def _parse_dt(raw: Any, field: str) -> datetime | None:
    if raw is None or raw == "":
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ReleaseValidationError(f"{field} must be an ISO timestamp") from exc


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


def release_payload(row: Any) -> dict[str, Any]:
    change_id = row.change_id
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "summary": row.summary,
        "state": row.state,
        "environment": row.environment,
        "change_id": str(change_id) if change_id is not None else None,
        "window_start": _iso(row.window_start),
        "window_end": _iso(row.window_end),
        "notes": row.notes,
        "mutated": False,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def deployment_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "release_id": str(row.release_id),
        "target_ref": row.target_ref,
        "status": row.status,
        "mutated": False,
        "notes": row.notes,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def find_release_idempotency(connection: Connection, tenant_id: UUID, key: str) -> UUID | None:
    row = connection.execute(
        text(
            """
            SELECT resource_id FROM change.release_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    return None if row is None else row.resource_id


def find_deployment_idempotency(connection: Connection, tenant_id: UUID, key: str) -> UUID | None:
    row = connection.execute(
        text(
            """
            SELECT resource_id FROM change.deployment_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    return None if row is None else row.resource_id


def get_release(connection: Connection, tenant_id: UUID, release_id: UUID) -> dict[str, Any] | None:
    row = connection.execute(
        text(_RELEASE_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": release_id},
    ).fetchone()
    if row is None:
        return None
    return release_payload(row)


def get_deployment(
    connection: Connection, tenant_id: UUID, deployment_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_DEPLOY_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": deployment_id},
    ).fetchone()
    if row is None:
        return None
    return deployment_payload(row)


def list_releases(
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
    sql = _RELEASE_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def list_deployments(
    connection: Connection, tenant_id: UUID, release_id: UUID
) -> dict[str, Any] | None:
    release = get_release(connection, tenant_id, release_id)
    if release is None:
        return None
    rows = connection.execute(
        text(
            _DEPLOY_SELECT
            + """
            WHERE tenant_id = :tenant_id AND release_id = :release_id
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"tenant_id": tenant_id, "release_id": release_id},
    ).fetchall()
    return {
        "release_id": str(release_id),
        "release_state": release["state"],
        "data": [deployment_payload(row) for row in rows],
    }


def _require_change(connection: Connection, tenant_id: UUID, change_id: Any) -> UUID | None:
    if change_id is None or change_id == "":
        return None
    try:
        cid = UUID(str(change_id))
    except ValueError as exc:
        raise ReleaseValidationError("change_id must be a UUID") from exc
    row = connection.execute(
        text(
            """
            SELECT id FROM change.changes
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": cid},
    ).fetchone()
    if row is None:
        raise ReleaseValidationError("change_id was not found for this tenant")
    return cid


def create_release(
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
        raise ReleaseValidationError("summary is required")
    environment = str(payload.get("environment") or "lab").strip()
    if environment not in ENVIRONMENTS:
        raise ReleaseValidationError("environment must be lab")
    state = str(payload.get("state") or "planned").strip()
    if state not in STATES:
        raise ReleaseValidationError("state is not a supported release state")
    change_id = _require_change(connection, tenant_id, payload.get("change_id"))
    actor_id = _actor_id(connection, actor)
    release_id = uuid4()
    display = _next_id(connection, tenant_id, "change.release_counters", "REL")
    connection.execute(
        text(
            """
            INSERT INTO change.releases (
                id, tenant_id, display_id, summary, state, environment, change_id,
                window_start, window_end, notes,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :summary, :state, :environment, :change_id,
                :window_start, :window_end, :notes,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": release_id,
            "tenant_id": tenant_id,
            "display_id": display,
            "summary": summary,
            "state": state,
            "environment": environment,
            "change_id": change_id,
            "window_start": _parse_dt(payload.get("window_start"), "window_start"),
            "window_end": _parse_dt(payload.get("window_end"), "window_end"),
            "notes": str(payload.get("notes") or "").strip() or None,
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO change.release_idempotency_keys (
                    tenant_id, key, resource_id, created_at
                )
                VALUES (:tenant_id, :key, :resource_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "resource_id": release_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="release.created",
        resource_type="change.releases",
        resource_id=str(release_id),
        correlation_id=correlation_id,
        summary=f"{display} env={environment} state={state}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=CREATED,
            aggregate_id=release_id,
            correlation_id=correlation_id,
            payload={"display_id": display, "environment": environment, "state": state},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_release(connection, tenant_id, release_id)
    assert loaded is not None
    return loaded


def transition_release(
    connection: Connection,
    *,
    tenant_id: UUID,
    release_id: UUID,
    actor: str,
    body: dict[str, Any],
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    current = connection.execute(
        text(_RELEASE_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": release_id},
    ).fetchone()
    if current is None:
        raise LookupError("release was not found")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    target = str(payload.get("to") or "").strip()
    allowed = TRANSITIONS.get(current.state, frozenset())
    if target not in allowed:
        raise TransitionError(f"cannot transition from {current.state} to {target or '(empty)'}")
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE change.releases
            SET state = :state,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "state": target,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": release_id,
        },
    )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="release.transitioned",
        resource_type="change.releases",
        resource_id=str(release_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} {current.state}->{target}",
        created_by=actor_id,
    )
    if target == "deployed":
        try:
            enqueue(
                connection,
                tenant_id=tenant_id,
                event_type=COMPLETED,
                aggregate_id=release_id,
                correlation_id=correlation_id,
                payload={"display_id": current.display_id, "state": target},
                created_by=actor_id,
            )
        except OutboxWriteError as exc:
            raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_release(connection, tenant_id, release_id)
    assert loaded is not None
    return loaded


def record_deployment(
    connection: Connection,
    *,
    tenant_id: UUID,
    release_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    release = get_release(connection, tenant_id, release_id)
    if release is None:
        raise LookupError("release was not found")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    target_ref = validate_target_ref(str(payload.get("target_ref") or ""))
    status = str(payload.get("status") or "recorded").strip()
    if status not in DEPLOYMENT_STATUSES:
        raise ReleaseValidationError("status is not a supported deployment status")
    actor_id = _actor_id(connection, actor)
    deployment_id = uuid4()
    display = _next_id(connection, tenant_id, "change.deployment_counters", "DEP")
    connection.execute(
        text(
            """
            INSERT INTO change.deployments (
                id, tenant_id, release_id, display_id, target_ref, status, mutated,
                notes, created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :release_id, :display_id, :target_ref, :status, FALSE,
                :notes, now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": deployment_id,
            "tenant_id": tenant_id,
            "release_id": release_id,
            "display_id": display,
            "target_ref": target_ref,
            "status": status,
            "notes": str(payload.get("notes") or "").strip() or None,
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO change.deployment_idempotency_keys (
                    tenant_id, key, resource_id, created_at
                )
                VALUES (:tenant_id, :key, :resource_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "resource_id": deployment_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="deployment.recorded",
        resource_type="change.deployments",
        resource_id=str(deployment_id),
        correlation_id=correlation_id,
        summary=f"{display} target={target_ref} mutated=false",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=DEPLOYMENT_RECORDED,
            aggregate_id=release_id,
            correlation_id=correlation_id,
            payload={
                "display_id": display,
                "target_ref": target_ref,
                "mutated": False,
                "status": status,
            },
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_deployment(connection, tenant_id, deployment_id)
    assert loaded is not None
    loaded["release_state"] = release["state"]
    return loaded
