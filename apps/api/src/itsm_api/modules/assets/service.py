"""IT asset writes share a transaction with audit and outbox. Not CIs."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.assets.types import (
    LIFECYCLE_CHANGED,
    LIFECYCLES,
    REGISTERED,
    TRANSITIONS,
    AssetValidationError,
    AuditUnavailableError,
    IdentityUnavailableError,
    TransitionError,
    VersionConflict,
)
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue

_SELECT = """
    SELECT id, tenant_id, display_id, name, asset_tag, owner, cost_center,
           lifecycle, configuration_item_id, acquired_on, warranty_until, notes,
           created_at, updated_at, record_version
    FROM cmdb.assets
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


def _parse_date(raw: Any, field: str) -> date | None:
    if raw is None or raw == "":
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError as exc:
        raise AssetValidationError(f"{field} must be an ISO date") from exc


def _next_display_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO cmdb.asset_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = cmdb.asset_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"AST-{int(row.last_value):07d}"


def asset_payload(row: Any) -> dict[str, Any]:
    ci_id = row.configuration_item_id
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "name": row.name,
        "asset_tag": row.asset_tag,
        "owner": row.owner,
        "cost_center": row.cost_center,
        "lifecycle": row.lifecycle,
        "configuration_item_id": str(ci_id) if ci_id is not None else None,
        "acquired_on": _iso(row.acquired_on),
        "warranty_until": _iso(row.warranty_until),
        "notes": row.notes,
        "is_configuration_item": False,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def find_idempotency(connection: Connection, tenant_id: UUID, key: str) -> UUID | None:
    row = connection.execute(
        text(
            """
            SELECT resource_id FROM cmdb.asset_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    return None if row is None else row.resource_id


def get_asset(connection: Connection, tenant_id: UUID, asset_id: UUID) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": asset_id},
    ).fetchone()
    if row is None:
        return None
    return asset_payload(row)


def list_assets(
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


def _require_ci(connection: Connection, tenant_id: UUID, configuration_item_id: Any) -> UUID | None:
    if configuration_item_id is None or configuration_item_id == "":
        return None
    try:
        ci_id = UUID(str(configuration_item_id))
    except ValueError as exc:
        raise AssetValidationError("configuration_item_id must be a UUID") from exc
    row = connection.execute(
        text(
            """
            SELECT id FROM cmdb.items
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": ci_id},
    ).fetchone()
    if row is None:
        raise AssetValidationError("configuration_item_id was not found for this tenant")
    return ci_id


def create_asset(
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
    name = str(payload.get("name") or "").strip()
    asset_tag = str(payload.get("asset_tag") or "").strip()
    if not name or not asset_tag:
        raise AssetValidationError("name and asset_tag are required")
    lifecycle = str(payload.get("lifecycle") or "ordered").strip()
    if lifecycle not in LIFECYCLES:
        raise AssetValidationError("lifecycle is not a supported asset state")
    ci_id = _require_ci(connection, tenant_id, payload.get("configuration_item_id"))
    actor_id = _actor_id(connection, actor)
    asset_id = uuid4()
    display = _next_display_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO cmdb.assets (
                id, tenant_id, display_id, name, asset_tag, owner, cost_center,
                lifecycle, configuration_item_id, acquired_on, warranty_until, notes,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :name, :asset_tag, :owner, :cost_center,
                :lifecycle, :ci_id, :acquired_on, :warranty_until, :notes,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": asset_id,
            "tenant_id": tenant_id,
            "display_id": display,
            "name": name,
            "asset_tag": asset_tag,
            "owner": str(payload.get("owner") or "").strip() or None,
            "cost_center": str(payload.get("cost_center") or "").strip() or None,
            "lifecycle": lifecycle,
            "ci_id": ci_id,
            "acquired_on": _parse_date(payload.get("acquired_on"), "acquired_on"),
            "warranty_until": _parse_date(payload.get("warranty_until"), "warranty_until"),
            "notes": str(payload.get("notes") or "").strip() or None,
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO cmdb.asset_idempotency_keys (
                    tenant_id, key, resource_id, created_at
                )
                VALUES (:tenant_id, :key, :resource_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "resource_id": asset_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="asset.registered",
        resource_type="cmdb.assets",
        resource_id=str(asset_id),
        correlation_id=correlation_id,
        summary=f"{display} {asset_tag} lifecycle={lifecycle}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=REGISTERED,
            aggregate_id=asset_id,
            correlation_id=correlation_id,
            payload={
                "display_id": display,
                "asset_tag": asset_tag,
                "lifecycle": lifecycle,
            },
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_asset(connection, tenant_id, asset_id)
    assert loaded is not None
    return loaded


def update_asset(
    connection: Connection,
    *,
    tenant_id: UUID,
    asset_id: UUID,
    actor: str,
    body: dict[str, Any],
    expected_version: int,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": asset_id},
    ).fetchone()
    if current is None:
        raise LookupError("asset was not found")
    if int(current.record_version) != expected_version:
        raise VersionConflict(int(current.record_version))
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    if "lifecycle" in payload:
        raise AssetValidationError("lifecycle changes must use POST /assets/{id}/transitions")
    name = current.name
    if "name" in payload:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise AssetValidationError("name is required")
    owner = current.owner
    if "owner" in payload:
        owner = str(payload.get("owner") or "").strip() or None
    cost_center = current.cost_center
    if "cost_center" in payload:
        cost_center = str(payload.get("cost_center") or "").strip() or None
    notes = current.notes
    if "notes" in payload:
        notes = str(payload.get("notes") or "").strip() or None
    ci_id = current.configuration_item_id
    if "configuration_item_id" in payload:
        ci_id = _require_ci(connection, tenant_id, payload.get("configuration_item_id"))
    acquired_on = current.acquired_on
    if "acquired_on" in payload:
        acquired_on = _parse_date(payload.get("acquired_on"), "acquired_on")
    warranty_until = current.warranty_until
    if "warranty_until" in payload:
        warranty_until = _parse_date(payload.get("warranty_until"), "warranty_until")
    actor_id = _actor_id(connection, actor)
    updated = connection.execute(
        text(
            """
            UPDATE cmdb.assets
            SET name = :name,
                owner = :owner,
                cost_center = :cost_center,
                notes = :notes,
                configuration_item_id = :ci_id,
                acquired_on = :acquired_on,
                warranty_until = :warranty_until,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id AND record_version = :version
            RETURNING id
            """
        ),
        {
            "name": name,
            "owner": owner,
            "cost_center": cost_center,
            "notes": notes,
            "ci_id": ci_id,
            "acquired_on": acquired_on,
            "warranty_until": warranty_until,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": asset_id,
            "version": expected_version,
        },
    ).fetchone()
    if updated is None:
        raise VersionConflict(int(current.record_version))
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="asset.updated",
        resource_type="cmdb.assets",
        resource_id=str(asset_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} updated",
        created_by=actor_id,
    )
    loaded = get_asset(connection, tenant_id, asset_id)
    assert loaded is not None
    return loaded


def transition_asset(
    connection: Connection,
    *,
    tenant_id: UUID,
    asset_id: UUID,
    actor: str,
    body: dict[str, Any],
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    current = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": asset_id},
    ).fetchone()
    if current is None:
        raise LookupError("asset was not found")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    target = str(payload.get("to") or "").strip()
    allowed = TRANSITIONS.get(current.lifecycle, frozenset())
    if target not in allowed:
        raise TransitionError(
            f"cannot transition from {current.lifecycle} to {target or '(empty)'}"
        )
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE cmdb.assets
            SET lifecycle = :lifecycle,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "lifecycle": target,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": asset_id,
        },
    )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="asset.lifecycle_changed",
        resource_type="cmdb.assets",
        resource_id=str(asset_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} {current.lifecycle}->{target}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=LIFECYCLE_CHANGED,
            aggregate_id=asset_id,
            correlation_id=correlation_id,
            payload={
                "display_id": current.display_id,
                "from": current.lifecycle,
                "to": target,
            },
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_asset(connection, tenant_id, asset_id)
    assert loaded is not None
    return loaded
