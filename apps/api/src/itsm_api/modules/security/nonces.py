"""Persist webhook nonces for replay detection. FORCE RLS on the table."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection


def find_nonce(connection: Connection, tenant_id: UUID, nonce: str) -> UUID | None:
    row = connection.execute(
        text(
            """
            SELECT event_id
            FROM integration.webhook_nonces
            WHERE tenant_id = :tenant_id AND nonce = :nonce
            """
        ),
        {"tenant_id": tenant_id, "nonce": nonce},
    ).fetchone()
    return row.event_id if row else None


def store_nonce(
    connection: Connection,
    *,
    tenant_id: UUID,
    nonce: str,
    event_id: UUID,
    actor_id: UUID,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO integration.webhook_nonces (
                id, tenant_id, nonce, event_id,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :nonce, :event_id,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "nonce": nonce,
            "event_id": event_id,
            "actor_id": actor_id,
        },
    )


def tenant_exists(connection: Connection, tenant_id: UUID) -> bool:
    row = connection.execute(
        text("SELECT 1 FROM tenant.tenants WHERE id = :id"),
        {"id": tenant_id},
    ).fetchone()
    return row is not None
