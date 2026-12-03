"""Insert audit rows in the same transaction as the originating write."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.outbox.service import AUDIT_RECORDED_TYPE, OutboxWriteError, enqueue


class AuditWriteError(Exception):
    """Audit insert failed; the caller must abort the originating write."""


def record_event(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    correlation_id: UUID | None = None,
    summary: str | None = None,
    created_by: UUID | None = None,
) -> UUID:
    event_id = uuid4()
    try:
        connection.execute(
            text(
                """
                INSERT INTO audit.events (
                    id, tenant_id, actor, action, resource_type, resource_id,
                    correlation_id, occurred_at, summary,
                    created_at, created_by, record_version
                )
                VALUES (
                    :id, :tenant_id, :actor, :action, :resource_type, :resource_id,
                    :correlation_id, now(), :summary,
                    now(), :created_by, 1
                )
                """
            ),
            {
                "id": event_id,
                "tenant_id": tenant_id,
                "actor": actor,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "correlation_id": correlation_id,
                "summary": summary,
                "created_by": created_by or PLATFORM_ACTOR_ID,
            },
        )
    except SQLAlchemyError as exc:
        raise AuditWriteError("audit insert failed") from exc
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=AUDIT_RECORDED_TYPE,
            event_id=event_id,
            aggregate_id=resource_id or event_id,
            correlation_id=correlation_id,
            payload={"action": action, "resource_type": resource_type},
            created_by=created_by or PLATFORM_ACTOR_ID,
        )
    except OutboxWriteError as exc:
        raise AuditWriteError("outbox insert failed") from exc
    return event_id


def upsert_setting_with_audit(
    connection: Connection,
    *,
    tenant_id: UUID,
    key: str,
    value: dict[str, Any],
    actor: str,
    correlation_id: UUID | None = None,
    created_by: UUID | None = None,
) -> dict[str, Any]:
    """Mutating tenant write. Audit insert failure aborts this transaction."""
    setting_id = uuid4()
    actor_id = created_by or PLATFORM_ACTOR_ID
    row = connection.execute(
        text(
            """
            INSERT INTO tenant.settings (
                id, tenant_id, key, value_json,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :key, CAST(:value AS jsonb),
                now(), :actor_id, now(), :actor_id, 1
            )
            ON CONFLICT (tenant_id, key) DO UPDATE SET
                value_json = EXCLUDED.value_json,
                updated_at = now(),
                updated_by = EXCLUDED.updated_by,
                record_version = tenant.settings.record_version + 1
            RETURNING id, tenant_id, key, value_json, record_version
            """
        ),
        {
            "id": setting_id,
            "tenant_id": tenant_id,
            "key": key,
            "value": json.dumps(value),
            "actor_id": actor_id,
        },
    ).fetchone()
    if row is None:
        raise AuditWriteError("setting write returned no row")
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="settings.update",
        resource_type="tenant.settings",
        resource_id=str(row.id),
        correlation_id=correlation_id,
        summary=f"Updated setting {key}",
        created_by=actor_id,
    )
    value_json = row.value_json
    if isinstance(value_json, str):
        value_json = json.loads(value_json)
    return {
        "id": str(row.id),
        "tenant_id": str(row.tenant_id),
        "key": row.key,
        "value": value_json,
        "record_version": int(row.record_version),
    }
