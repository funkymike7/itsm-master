"""Catalog offering writes share a transaction with audit."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.requests.states import RequestValidationError, VersionConflict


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
            INSERT INTO catalog.display_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = catalog.display_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"OFF-{int(row.last_value):07d}"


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


def to_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "name": row.name,
        "description": row.description,
        "owner": row.owner,
        "form_schema": _load(row.form_schema),
        "schema_version": int(row.schema_version),
        "eligibility": _load(row.eligibility),
        "fulfillment_workflow": _load(row.fulfillment_workflow),
        "sla_target": row.sla_target,
        "requires_approval": bool(row.requires_approval),
        "requires_entitlement": bool(row.requires_entitlement),
        "entitlement_key": row.entitlement_key,
        "state": row.state,
        "record_version": int(row.record_version),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


_SELECT = """
    SELECT id, tenant_id, display_id, name, description, owner, form_schema,
           schema_version, eligibility, fulfillment_workflow, sla_target,
           requires_approval, requires_entitlement, entitlement_key, state,
           created_at, updated_at, record_version
    FROM catalog.offerings
"""


def get_offering(
    connection: Connection, tenant_id: UUID, offering_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": offering_id},
    ).fetchone()
    if row is None:
        return None
    return to_payload(row)


def get_offering_row(connection: Connection, tenant_id: UUID, offering_id: UUID) -> Any:
    return connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": offering_id},
    ).fetchone()


def list_offerings(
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


def find_by_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT offering_id FROM catalog.idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_offering(connection, tenant_id, row.offering_id)


def create_offering(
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
    name = str(body.get("name") or "").strip()
    if not name:
        raise RequestValidationError("name is required")
    if body.get("requires_entitlement") and not str(body.get("entitlement_key") or "").strip():
        raise RequestValidationError("entitlement_key is required for sensitive offerings")
    actor_id = _actor_id(connection, actor)
    offering_id = uuid4()
    display_id = _next_display_id(connection, tenant_id)
    workflow = body.get("fulfillment_workflow") or {"tasks": []}
    connection.execute(
        text(
            """
            INSERT INTO catalog.offerings (
                id, tenant_id, display_id, name, description, owner, form_schema,
                schema_version, eligibility, fulfillment_workflow, sla_target,
                requires_approval, requires_entitlement, entitlement_key, state,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :name, :description, :owner,
                CAST(:form_schema AS jsonb), 1, CAST(:eligibility AS jsonb),
                CAST(:workflow AS jsonb), :sla_target,
                :requires_approval, :requires_entitlement, :entitlement_key,
                'published', now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": offering_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "name": name,
            "description": body.get("description"),
            "owner": body.get("owner") or actor,
            "form_schema": _dump(body.get("form_schema") or {}),
            "eligibility": _dump(body.get("eligibility") or {}),
            "workflow": _dump(workflow),
            "sla_target": body.get("sla_target"),
            "requires_approval": bool(body.get("requires_approval")),
            "requires_entitlement": bool(body.get("requires_entitlement")),
            "entitlement_key": body.get("entitlement_key"),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO catalog.idempotency_keys (tenant_id, key, offering_id, created_at)
            VALUES (:tenant_id, :key, :offering_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "offering_id": offering_id},
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="catalog.offering_created",
        resource_type="catalog.offerings",
        resource_id=str(offering_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    created = get_offering(connection, tenant_id, offering_id)
    assert created is not None
    return created


def update_offering(
    connection: Connection,
    *,
    tenant_id: UUID,
    offering_id: UUID,
    actor: str,
    body: dict[str, Any],
    expected_version: int,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = get_offering_row(connection, tenant_id, offering_id)
    if current is None:
        raise LookupError("offering not found")
    if int(current.record_version) != expected_version:
        raise VersionConflict(int(current.record_version))
    actor_id = _actor_id(connection, actor)
    schema_version = int(current.schema_version)
    form_schema = body["form_schema"] if "form_schema" in body else _load(current.form_schema)
    if "form_schema" in body:
        schema_version += 1
    connection.execute(
        text(
            """
            UPDATE catalog.offerings SET
                name = :name,
                description = :description,
                owner = :owner,
                form_schema = CAST(:form_schema AS jsonb),
                schema_version = :schema_version,
                eligibility = CAST(:eligibility AS jsonb),
                fulfillment_workflow = CAST(:workflow AS jsonb),
                sla_target = :sla_target,
                requires_approval = :requires_approval,
                requires_entitlement = :requires_entitlement,
                entitlement_key = :entitlement_key,
                state = :state,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id AND record_version = :version
            """
        ),
        {
            "name": str(body["name"]).strip() if "name" in body else current.name,
            "description": body["description"] if "description" in body else current.description,
            "owner": body["owner"] if "owner" in body else current.owner,
            "form_schema": _dump(form_schema),
            "schema_version": schema_version,
            "eligibility": _dump(
                body["eligibility"] if "eligibility" in body else _load(current.eligibility)
            ),
            "workflow": _dump(
                body["fulfillment_workflow"]
                if "fulfillment_workflow" in body
                else _load(current.fulfillment_workflow)
            ),
            "sla_target": body["sla_target"] if "sla_target" in body else current.sla_target,
            "requires_approval": (
                bool(body["requires_approval"])
                if "requires_approval" in body
                else current.requires_approval
            ),
            "requires_entitlement": (
                bool(body["requires_entitlement"])
                if "requires_entitlement" in body
                else current.requires_entitlement
            ),
            "entitlement_key": (
                body["entitlement_key"] if "entitlement_key" in body else current.entitlement_key
            ),
            "state": body["state"] if "state" in body else current.state,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": offering_id,
            "version": expected_version,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="catalog.offering_updated",
        resource_type="catalog.offerings",
        resource_id=str(offering_id),
        correlation_id=correlation_id,
        summary=f"Updated {current.display_id}",
        created_by=actor_id,
    )
    updated = get_offering(connection, tenant_id, offering_id)
    assert updated is not None
    return updated
