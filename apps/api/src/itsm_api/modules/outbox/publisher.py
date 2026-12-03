"""Drain unpublished outbox rows to RabbitMQ. At-least-once; unique (tenant_id, event_id)."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from typing import Any
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from itsm_api.modules.outbox.service import enqueue_heartbeats

EXCHANGE = "itsm.events"


def routing_key(tenant_id: UUID, event_type: str) -> str:
    return f"itsm.{tenant_id}.{event_type}"


class MemoryBroker:
    """In-process broker for tests. Does not open a network socket."""

    def __init__(self) -> None:
        self.published: list[tuple[str, dict[str, Any]]] = []

    def publish(self, key: str, body: dict[str, Any]) -> None:
        self.published.append((key, body))


def rabbitmq_url() -> str:
    return os.environ.get("RABBITMQ_URL", "").strip()


def _pika_broker(url: str) -> Callable[[str, dict[str, Any]], None]:
    import pika

    params = pika.URLParameters(url)
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)

    def publish(key: str, body: dict[str, Any]) -> None:
        channel.basic_publish(
            exchange=EXCHANGE,
            routing_key=key,
            body=json.dumps(body).encode("utf-8"),
            mandatory=False,
        )

    publish.close = connection.close  # type: ignore[attr-defined]
    return publish


def unpublished_rows(connection: Connection) -> list[Any]:
    return list(
        connection.execute(
            text(
                """
                SELECT id, tenant_id, event_id, event_type, payload
                FROM integration.outbox
                WHERE published_at IS NULL
                ORDER BY created_at ASC, id ASC
                """
            )
        ).fetchall()
    )


def mark_published(connection: Connection, row_id: UUID) -> None:
    connection.execute(
        text(
            """
            UPDATE integration.outbox
            SET published_at = now(),
                updated_at = now(),
                record_version = record_version + 1
            WHERE id = :id
            """
        ),
        {"id": row_id},
    )


def drain(
    connection: Connection,
    publish: Callable[[str, dict[str, Any]], None],
) -> int:
    """Publish unpublished rows. tenant_id comes from the row, not the payload."""
    count = 0
    for row in unpublished_rows(connection):
        payload = row.payload
        if isinstance(payload, str):
            payload = json.loads(payload)
        if not isinstance(payload, dict):
            payload = {}
        key = routing_key(row.tenant_id, row.event_type)
        publish(key, payload)
        mark_published(connection, row.id)
        count += 1
    return count


def migrator_engine() -> Engine:
    url = os.environ.get("DATABASE_MIGRATOR_URL", "")
    if not url:
        from itsm_api.config import get_settings

        url = get_settings().database_migrator_url
    return create_engine(url, pool_pre_ping=True)


def publish_heartbeat(publish: Callable[[str, dict[str, Any]], None] | None = None) -> int:
    """Enqueue platform.ready if missing, then drain unpublished rows."""
    closer = None
    if publish is None:
        url = rabbitmq_url()
        if not url:
            raise RuntimeError("RABBITMQ_URL is not set")
        publish = _pika_broker(url)
        closer = getattr(publish, "close", None)
    engine = migrator_engine()
    try:
        with engine.begin() as conn:
            enqueue_heartbeats(conn)
            return drain(conn, publish)
    finally:
        if callable(closer):
            closer()


def main() -> None:
    n = publish_heartbeat()
    print(f"published {n} outbox rows")


if __name__ == "__main__":
    main()
