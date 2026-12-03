"""Request and work-order writes share a transaction with audit and outbox."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.catalog.service import get_offering_row
from itsm_api.modules.forms.service import assert_request_form_values
from itsm_api.modules.outbox.service import enqueue
from itsm_api.modules.requests.states import (
    EntitlementError,
    RequestValidationError,
    VersionConflict,
    validate_request_transition,
    validate_work_order_transition,
)

REQUEST_CREATED = "request.created"
REQUEST_FULFILLED = "request.fulfilled"
WORK_ORDER_CREATED = "work_order.created"
WORK_ORDER_COMPLETED = "work_order.completed"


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


def _work_orders(connection: Connection, tenant_id: UUID, request_id: UUID) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            _WO_SELECT
            + " WHERE tenant_id = :tenant_id AND request_id = :request_id"
            + " ORDER BY display_id ASC"
        ),
        {"tenant_id": tenant_id, "request_id": request_id},
    ).fetchall()
    return [work_order_payload(row) for row in rows]


def request_payload(row: Any, work_orders: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    payload = {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "offering_id": str(row.offering_id),
        "offering_version": int(row.offering_version),
        "summary": row.summary,
        "form_values": _load(row.form_values),
        "state": row.state,
        "requester": row.requester,
        "entitlement_checked": bool(row.entitlement_checked),
        "record_version": int(row.record_version),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }
    if work_orders is not None:
        payload["work_orders"] = work_orders
    return payload


def work_order_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "request_id": str(row.request_id),
        "summary": row.summary,
        "state": row.state,
        "assignee": row.assignee,
        "depends_on_id": str(row.depends_on_id) if row.depends_on_id else None,
        "blocked_reason": row.blocked_reason,
        "record_version": int(row.record_version),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


_REQ_SELECT = """
    SELECT id, tenant_id, display_id, offering_id, offering_version, summary,
           form_values, state, requester, entitlement_checked,
           created_at, updated_at, record_version
    FROM request.requests
"""

_WO_SELECT = """
    SELECT id, tenant_id, display_id, request_id, summary, state, assignee,
           depends_on_id, blocked_reason, created_at, updated_at, record_version
    FROM request.work_orders
"""


def get_request(connection: Connection, tenant_id: UUID, request_id: UUID) -> dict[str, Any] | None:
    row = connection.execute(
        text(_REQ_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": request_id},
    ).fetchone()
    if row is None:
        return None
    return request_payload(row, _work_orders(connection, tenant_id, request_id))


def get_work_order(
    connection: Connection, tenant_id: UUID, work_order_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_WO_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": work_order_id},
    ).fetchone()
    if row is None:
        return None
    return work_order_payload(row)


def list_requests(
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
    sql = _REQ_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def list_work_orders(
    connection: Connection,
    tenant_id: UUID,
    *,
    after: UUID | None,
    limit: int,
    request_id: UUID | None = None,
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if request_id is not None:
        clauses.append("request_id = :request_id")
        params["request_id"] = request_id
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _WO_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def find_request_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT request_id FROM request.idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_request(connection, tenant_id, row.request_id)


def find_work_order_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT work_order_id FROM request.work_order_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_work_order(connection, tenant_id, row.work_order_id)


def _check_entitlement(offering: Any, body: dict[str, Any]) -> bool:
    if not offering.requires_entitlement:
        return False
    provided = body.get("entitlement") or body.get("entitlement_key")
    if str(provided or "").strip() != str(offering.entitlement_key or "").strip():
        raise EntitlementError("entitlement does not match this offering")
    return True


def _spawn_work_orders(
    connection: Connection,
    *,
    tenant_id: UUID,
    request_id: UUID,
    actor: str,
    actor_id: UUID,
    workflow: Any,
    correlation_id: UUID | None,
) -> None:
    tasks = workflow.get("tasks") if isinstance(workflow, dict) else None
    if not isinstance(tasks, list):
        return
    created: list[UUID] = []
    for task in tasks:
        if not isinstance(task, dict):
            continue
        summary = str(task.get("summary") or "").strip()
        if not summary:
            continue
        depends_on_id = None
        dep = task.get("depends_on_index")
        if isinstance(dep, int) and 0 <= dep < len(created):
            depends_on_id = created[dep]
        work_order_id = _insert_work_order(
            connection,
            tenant_id=tenant_id,
            request_id=request_id,
            actor=actor,
            actor_id=actor_id,
            summary=summary,
            depends_on_id=depends_on_id,
            correlation_id=correlation_id,
        )
        created.append(work_order_id)


def _insert_work_order(
    connection: Connection,
    *,
    tenant_id: UUID,
    request_id: UUID,
    actor: str,
    actor_id: UUID,
    summary: str,
    depends_on_id: UUID | None,
    correlation_id: UUID | None,
    assignee: str | None = None,
) -> UUID:
    work_order_id = uuid4()
    display_id = _next_id(connection, tenant_id, "request.work_order_counters", "WO")
    connection.execute(
        text(
            """
            INSERT INTO request.work_orders (
                id, tenant_id, display_id, request_id, summary, state, assignee,
                depends_on_id, blocked_reason,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :request_id, :summary, 'queued',
                :assignee, :depends_on_id, NULL,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": work_order_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "request_id": request_id,
            "summary": summary,
            "assignee": assignee,
            "depends_on_id": depends_on_id,
            "actor_id": actor_id,
        },
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=WORK_ORDER_CREATED,
        aggregate_id=work_order_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "request_id": str(request_id)},
        created_by=actor_id,
    )
    return work_order_id


def create_request(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    existing = find_request_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing
    summary = str(body.get("summary") or "").strip()
    if not summary:
        raise RequestValidationError("summary is required")
    try:
        offering_id = UUID(str(body.get("offering_id")))
    except (ValueError, TypeError) as exc:
        raise RequestValidationError("offering_id is required") from exc
    offering = get_offering_row(connection, tenant_id, offering_id)
    if offering is None:
        raise LookupError("offering not found")
    if offering.state != "published":
        raise RequestValidationError("offering is not published")
    assert_request_form_values(connection, tenant_id, offering_id, body.get("form_values"))
    checked = False
    if offering.requires_entitlement and (body.get("entitlement") or body.get("entitlement_key")):
        checked = _check_entitlement(offering, body)
    actor_id = _actor_id(connection, actor)
    request_id = uuid4()
    display_id = _next_id(connection, tenant_id, "request.request_counters", "REQ")
    connection.execute(
        text(
            """
            INSERT INTO request.requests (
                id, tenant_id, display_id, offering_id, offering_version, summary,
                form_values, state, requester, entitlement_checked,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :offering_id, :offering_version,
                :summary, CAST(:form_values AS jsonb), 'submitted', :requester,
                :checked, now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": request_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "offering_id": offering_id,
            "offering_version": int(offering.schema_version),
            "summary": summary,
            "form_values": _dump(body.get("form_values") or {}),
            "requester": actor,
            "checked": checked,
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO request.idempotency_keys (tenant_id, key, request_id, created_at)
            VALUES (:tenant_id, :key, :request_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "request_id": request_id},
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="request.created",
        resource_type="request.requests",
        resource_id=str(request_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=REQUEST_CREATED,
        aggregate_id=request_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "offering_id": str(offering_id)},
        created_by=actor_id,
    )
    created = get_request(connection, tenant_id, request_id)
    assert created is not None
    return created


def update_request(
    connection: Connection,
    *,
    tenant_id: UUID,
    request_id: UUID,
    actor: str,
    body: dict[str, Any],
    expected_version: int,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_REQ_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": request_id},
    ).fetchone()
    if current is None:
        raise LookupError("request not found")
    if int(current.record_version) != expected_version:
        raise VersionConflict(int(current.record_version))
    summary = body["summary"] if "summary" in body else current.summary
    if not str(summary).strip():
        raise RequestValidationError("summary is required")
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE request.requests SET
                summary = :summary,
                form_values = CAST(:form_values AS jsonb),
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id AND record_version = :version
            """
        ),
        {
            "summary": str(summary).strip(),
            "form_values": _dump(
                body["form_values"] if "form_values" in body else _load(current.form_values)
            ),
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": request_id,
            "version": expected_version,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="request.updated",
        resource_type="request.requests",
        resource_id=str(request_id),
        correlation_id=correlation_id,
        summary=f"Updated {current.display_id}",
        created_by=actor_id,
    )
    updated = get_request(connection, tenant_id, request_id)
    assert updated is not None
    return updated


def transition_request(
    connection: Connection,
    *,
    tenant_id: UUID,
    request_id: UUID,
    actor: str,
    target: str,
    reason: str | None,
    body: dict[str, Any],
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_REQ_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": request_id},
    ).fetchone()
    if current is None:
        raise LookupError("request not found")
    offering = get_offering_row(connection, tenant_id, current.offering_id)
    if offering is None:
        raise LookupError("offering not found")
    validate_request_transition(
        current.state,
        target,
        requires_approval=bool(offering.requires_approval),
        reason=reason,
    )
    actor_id = _actor_id(connection, actor)
    entitlement_checked = current.entitlement_checked
    if target == "fulfilling" and offering.requires_entitlement:
        entitlement_checked = _check_entitlement(offering, body) or entitlement_checked
        if not entitlement_checked:
            raise EntitlementError("entitlement does not match this offering")
    if target == "fulfilled":
        open_rows = connection.execute(
            text(
                """
                SELECT count(*) AS n FROM request.work_orders
                WHERE tenant_id = :tenant_id AND request_id = :request_id
                  AND state IN ('queued', 'assigned', 'in_progress', 'blocked')
                """
            ),
            {"tenant_id": tenant_id, "request_id": request_id},
        ).fetchone()
        if open_rows is not None and int(open_rows.n) > 0:
            raise TransitionErrorOpenWork()
    connection.execute(
        text(
            """
            UPDATE request.requests SET
                state = :state,
                entitlement_checked = :checked,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "state": target,
            "checked": entitlement_checked,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": request_id,
        },
    )
    if target == "fulfilling" and current.state != "fulfilling":
        _spawn_work_orders(
            connection,
            tenant_id=tenant_id,
            request_id=request_id,
            actor=actor,
            actor_id=actor_id,
            workflow=_load(offering.fulfillment_workflow),
            correlation_id=correlation_id,
        )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="request.transitioned",
        resource_type="request.requests",
        resource_id=str(request_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} {current.state} → {target}",
        created_by=actor_id,
    )
    if target == "fulfilled":
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=REQUEST_FULFILLED,
            aggregate_id=request_id,
            correlation_id=correlation_id,
            payload={"display_id": current.display_id, "from": current.state},
            created_by=actor_id,
        )
    updated = get_request(connection, tenant_id, request_id)
    assert updated is not None
    return updated


def create_work_order(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    existing = find_work_order_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing
    summary = str(body.get("summary") or "").strip()
    if not summary:
        raise RequestValidationError("summary is required")
    try:
        request_id = UUID(str(body.get("request_id")))
    except (ValueError, TypeError) as exc:
        raise RequestValidationError("request_id is required") from exc
    parent = connection.execute(
        text(_REQ_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": request_id},
    ).fetchone()
    if parent is None:
        raise LookupError("request not found")
    if parent.state not in {"awaiting_approval", "fulfilling"}:
        raise RequestValidationError("work orders can only be added to an open request")
    depends_on_id = None
    if body.get("depends_on_id"):
        try:
            depends_on_id = UUID(str(body.get("depends_on_id")))
        except (ValueError, TypeError) as exc:
            raise RequestValidationError("depends_on_id must be a UUID") from exc
        dep = get_work_order(connection, tenant_id, depends_on_id)
        if dep is None or dep["request_id"] != str(request_id):
            raise LookupError("predecessor work order not found")
    actor_id = _actor_id(connection, actor)
    work_order_id = _insert_work_order(
        connection,
        tenant_id=tenant_id,
        request_id=request_id,
        actor=actor,
        actor_id=actor_id,
        summary=summary,
        depends_on_id=depends_on_id,
        correlation_id=correlation_id,
        assignee=body.get("assignee"),
    )
    connection.execute(
        text(
            """
            INSERT INTO request.work_order_idempotency_keys
                (tenant_id, key, work_order_id, created_at)
            VALUES (:tenant_id, :key, :work_order_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "work_order_id": work_order_id},
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="work_order.created",
        resource_type="request.work_orders",
        resource_id=str(work_order_id),
        correlation_id=correlation_id,
        summary=f"Created work order on {parent.display_id}",
        created_by=actor_id,
    )
    created = get_work_order(connection, tenant_id, work_order_id)
    assert created is not None
    return created


def update_work_order(
    connection: Connection,
    *,
    tenant_id: UUID,
    work_order_id: UUID,
    actor: str,
    body: dict[str, Any],
    expected_version: int,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_WO_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": work_order_id},
    ).fetchone()
    if current is None:
        raise LookupError("work order not found")
    if int(current.record_version) != expected_version:
        raise VersionConflict(int(current.record_version))
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE request.work_orders SET
                summary = :summary,
                assignee = :assignee,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id AND record_version = :version
            """
        ),
        {
            "summary": str(body["summary"]).strip() if "summary" in body else current.summary,
            "assignee": body["assignee"] if "assignee" in body else current.assignee,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": work_order_id,
            "version": expected_version,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="work_order.updated",
        resource_type="request.work_orders",
        resource_id=str(work_order_id),
        correlation_id=correlation_id,
        summary=f"Updated {current.display_id}",
        created_by=actor_id,
    )
    updated = get_work_order(connection, tenant_id, work_order_id)
    assert updated is not None
    return updated


def transition_work_order(
    connection: Connection,
    *,
    tenant_id: UUID,
    work_order_id: UUID,
    actor: str,
    target: str,
    reason: str | None,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_WO_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": work_order_id},
    ).fetchone()
    if current is None:
        raise LookupError("work order not found")
    dependency_complete = True
    if current.depends_on_id is not None:
        pred = get_work_order(connection, tenant_id, current.depends_on_id)
        dependency_complete = pred is not None and pred["state"] == "completed"
    validate_work_order_transition(
        current.state,
        target,
        reason=reason,
        dependency_complete=dependency_complete,
    )
    actor_id = _actor_id(connection, actor)
    blocked_reason = reason.strip() if target == "blocked" and reason else None
    if target != "blocked":
        blocked_reason = None
    connection.execute(
        text(
            """
            UPDATE request.work_orders SET
                state = :state,
                blocked_reason = :blocked_reason,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "state": target,
            "blocked_reason": blocked_reason,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": work_order_id,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="work_order.transitioned",
        resource_type="request.work_orders",
        resource_id=str(work_order_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} {current.state} → {target}",
        created_by=actor_id,
    )
    if target == "completed":
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=WORK_ORDER_COMPLETED,
            aggregate_id=work_order_id,
            correlation_id=correlation_id,
            payload={"display_id": current.display_id, "request_id": str(current.request_id)},
            created_by=actor_id,
        )
    updated = get_work_order(connection, tenant_id, work_order_id)
    assert updated is not None
    return updated


class TransitionErrorOpenWork(ValueError):
    """Request still has open work orders."""

    def __init__(self) -> None:
        super().__init__("open work orders must complete or cancel before fulfillment")
