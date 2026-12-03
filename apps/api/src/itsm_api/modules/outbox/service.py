"""Enqueue domain events in the same PostgreSQL transaction as the write."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from itsm_api.lab import PLATFORM_ACTOR_ID, TENANT_ALPHA_ID, TENANT_BETA_ID

HEARTBEAT_TYPE = "platform.ready"
AUDIT_RECORDED_TYPE = "audit.recorded"


class OutboxWriteError(Exception):
    """Outbox insert failed; the caller must abort the originating write."""


def envelope(
    *,
    event_id: UUID,
    event_type: str,
    tenant_id: UUID,
    aggregate_id: UUID | str | None = None,
    correlation_id: UUID | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "event_id": str(event_id),
        "type": event_type,
        "schema_version": 1,
        "tenant_id": str(tenant_id),
        "occurred_at": datetime.now(UTC).isoformat(),
        "aggregate_id": str(aggregate_id) if aggregate_id is not None else str(event_id),
        "aggregate_version": 1,
        "correlation_id": str(correlation_id) if correlation_id else None,
        "causation_id": str(event_id),
        "payload": payload or {},
    }


def enqueue(
    connection: Connection,
    *,
    tenant_id: UUID,
    event_type: str,
    event_id: UUID | None = None,
    payload: dict[str, Any] | None = None,
    aggregate_id: UUID | str | None = None,
    correlation_id: UUID | None = None,
    created_by: UUID | None = None,
) -> UUID:
    """Insert an outbox row. tenant_id is a column, not taken from payload alone."""
    if tenant_id is None:
        raise OutboxWriteError("tenant_id is required on outbox rows")
    eid = event_id or uuid4()
    body = envelope(
        event_id=eid,
        event_type=event_type,
        tenant_id=tenant_id,
        aggregate_id=aggregate_id,
        correlation_id=correlation_id,
        payload=payload,
    )
    actor = created_by or PLATFORM_ACTOR_ID
    try:
        connection.execute(
            text(
                """
                INSERT INTO integration.outbox (
                    id, tenant_id, event_id, event_type, payload, published_at,
                    created_at, created_by, updated_at, updated_by, record_version
                )
                VALUES (
                    :id, :tenant_id, :event_id, :event_type, CAST(:payload AS jsonb), NULL,
                    now(), :actor, now(), :actor, 1
                )
                ON CONFLICT (tenant_id, event_id) DO NOTHING
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": tenant_id,
                "event_id": eid,
                "event_type": event_type,
                "payload": json.dumps(body),
                "actor": actor,
            },
        )
    except SQLAlchemyError as exc:
        raise OutboxWriteError("outbox insert failed") from exc
    return eid


def heartbeat_event_id(tenant_id: UUID) -> UUID:
    return uuid5(NAMESPACE_URL, f"itsm:outbox:platform.ready:{tenant_id}")


def enqueue_heartbeat(connection: Connection, tenant_id: UUID) -> UUID:
    return enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=HEARTBEAT_TYPE,
        event_id=heartbeat_event_id(tenant_id),
        payload={"status": "ready"},
        aggregate_id=tenant_id,
    )


def enqueue_heartbeats(connection: Connection) -> list[UUID]:
    return [enqueue_heartbeat(connection, tid) for tid in (TENANT_ALPHA_ID, TENANT_BETA_ID)]
