"""Correlate ingested events by topology, time, and explicit rules."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.cmdb.service import get_item, impact_graph
from itsm_api.modules.events.types import (
    CORRELATION_MAX_DEPTH,
    FLAP_THRESHOLD,
    TIME_WINDOW_SECONDS,
    WINDOW_SCOPES,
    EventValidationError,
    correlation_key,
    maintenance_matches,
    resource_identity,
    resource_service_id,
    should_correlate,
)
from itsm_api.modules.outbox.service import enqueue

CORRELATED_TYPE = "event.correlated"
CLEARED_TYPE = "event.cleared"

_GROUP_SELECT = """
    SELECT id, tenant_id, display_id, status, rule, flap_count, incident_id,
           created_at, updated_at, record_version
    FROM events.correlation_groups
"""
_WIN_SELECT = """
    SELECT id, tenant_id, display_id, scope_type, scope_id, starts_at, ends_at,
           reason, created_at, updated_at, record_version
    FROM events.maintenance_windows
"""


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _as_utc(value: Any) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    text_value = str(value).strip()
    if text_value.endswith("Z"):
        text_value = text_value[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text_value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _next_id(connection: Connection, tenant_id: UUID, table: str, prefix: str) -> str:
    if table == "events.window_counters":
        sql = """
            INSERT INTO events.window_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = events.window_counters.last_value + 1
            RETURNING last_value
            """
    else:
        sql = """
            INSERT INTO events.group_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = events.group_counters.last_value + 1
            RETURNING last_value
            """
    row = connection.execute(text(sql), {"tenant_id": tenant_id}).fetchone()
    assert row is not None
    return f"{prefix}-{int(row.last_value):07d}"


def group_payload(row: Any, members: list[str] | None = None) -> dict[str, Any]:
    flap = int(row.flap_count)
    payload = {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "status": row.status,
        "rule": row.rule,
        "flap_count": flap,
        "flapping": flap >= FLAP_THRESHOLD,
        "incident_id": str(row.incident_id) if getattr(row, "incident_id", None) else None,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }
    if members is not None:
        payload["member_ids"] = members
    return payload


def window_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "scope_type": row.scope_type,
        "scope_id": row.scope_id,
        "starts_at": _iso(row.starts_at),
        "ends_at": _iso(row.ends_at),
        "reason": row.reason,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_group(connection: Connection, tenant_id: UUID, group_id: UUID) -> dict[str, Any] | None:
    row = connection.execute(
        text(_GROUP_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": group_id},
    ).fetchone()
    if row is None:
        return None
    members = [
        str(item[0])
        for item in connection.execute(
            text(
                "SELECT event_id FROM events.group_members "
                "WHERE tenant_id = :tenant_id AND group_id = :id ORDER BY added_at ASC"
            ),
            {"tenant_id": tenant_id, "id": group_id},
        ).fetchall()
    ]
    return group_payload(row, members)


def list_groups(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _GROUP_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def get_window(
    connection: Connection, tenant_id: UUID, window_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_WIN_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": window_id},
    ).fetchone()
    return window_payload(row) if row else None


def list_windows(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _WIN_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def find_window_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            "SELECT window_id FROM events.window_idempotency_keys "
            "WHERE tenant_id = :tenant_id AND key = :key"
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_window(connection, tenant_id, row.window_id)


def create_window(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    existing = find_window_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing
    scope_type = str(body.get("scope_type") or "").strip()
    scope_id = str(body.get("scope_id") or "").strip()
    if scope_type not in WINDOW_SCOPES:
        raise EventValidationError(f"scope_type must be one of {', '.join(WINDOW_SCOPES)}")
    if not scope_id:
        raise EventValidationError("scope_id is required")
    if not body.get("starts_at") or not body.get("ends_at"):
        raise EventValidationError("starts_at and ends_at are required")
    starts_at = _as_utc(body.get("starts_at"))
    ends_at = _as_utc(body.get("ends_at"))
    if ends_at <= starts_at:
        raise EventValidationError("ends_at must be after starts_at")
    actor_id = _actor_id(connection, actor)
    window_id = uuid4()
    display_id = _next_id(connection, tenant_id, "events.window_counters", "WIN")
    connection.execute(
        text(
            """
            INSERT INTO events.maintenance_windows (
                id, tenant_id, display_id, scope_type, scope_id, starts_at, ends_at,
                reason, created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :scope_type, :scope_id, :starts_at, :ends_at,
                :reason, now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": window_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "scope_type": scope_type,
            "scope_id": scope_id,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "reason": body.get("reason"),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO events.window_idempotency_keys (tenant_id, key, window_id, created_at)
            VALUES (:tenant_id, :key, :window_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "window_id": window_id},
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="event.window_created",
        resource_type="events.maintenance_windows",
        resource_id=str(window_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    created = get_window(connection, tenant_id, window_id)
    assert created is not None
    return created


def _topology_identities(connection: Connection, tenant_id: UUID, identity: str) -> set[str]:
    ids: set[str] = set()
    if identity:
        ids.add(identity)
        row = connection.execute(
            text(
                "SELECT id FROM cmdb.items "
                "WHERE tenant_id = :tenant_id AND external_id = :external_id"
            ),
            {"tenant_id": tenant_id, "external_id": identity},
        ).fetchone()
        if row is None:
            return ids
        graph = impact_graph(
            connection, tenant_id, row.id, max_depth=CORRELATION_MAX_DEPTH
        )
        for node in graph["nodes"]:
            item = get_item(connection, tenant_id, UUID(node["id"]))
            if item and item.get("external_id"):
                ids.add(str(item["external_id"]))
    return ids


def _matching_window(
    connection: Connection,
    tenant_id: UUID,
    *,
    identity: str,
    service_id: str,
    observed_at: datetime,
) -> Any | None:
    rows = connection.execute(
        text(
            _WIN_SELECT
            + " WHERE tenant_id = :tenant_id AND starts_at <= :obs AND ends_at >= :obs "
            + "ORDER BY starts_at ASC"
        ),
        {"tenant_id": tenant_id, "obs": observed_at},
    ).fetchall()
    for row in rows:
        if maintenance_matches(
            scope_type=row.scope_type,
            scope_id=row.scope_id,
            identity=identity,
            service_id=service_id,
            observed_at=observed_at,
            starts_at=_as_utc(row.starts_at),
            ends_at=_as_utc(row.ends_at),
        ):
            return row
    return None


def _set_suppressed(
    connection: Connection,
    tenant_id: UUID,
    event_id: UUID,
    window_id: UUID,
    actor_id: UUID,
) -> None:
    connection.execute(
        text(
            """
            UPDATE events.normalized SET
                suppressed = true,
                maintenance_window_id = :window_id,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "window_id": window_id,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": event_id,
        },
    )


def _member_group(connection: Connection, tenant_id: UUID, event_id: UUID) -> Any | None:
    row = connection.execute(
        text(
            "SELECT group_id FROM events.group_members "
            "WHERE tenant_id = :tenant_id AND event_id = :event_id"
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).fetchone()
    if row is None:
        return None
    return connection.execute(
        text(_GROUP_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": row.group_id},
    ).fetchone()


def _open_members(connection: Connection, tenant_id: UUID, group_id: UUID) -> int:
    row = connection.execute(
        text(
            """
            SELECT count(*) FROM events.group_members m
            JOIN events.normalized n ON n.tenant_id = m.tenant_id AND n.id = m.event_id
            WHERE m.tenant_id = :tenant_id AND m.group_id = :group_id
              AND n.status = 'open' AND n.suppressed = false
            """
        ),
        {"tenant_id": tenant_id, "group_id": group_id},
    ).fetchone()
    return int(row[0]) if row else 0


def _set_group_status(
    connection: Connection,
    tenant_id: UUID,
    group_id: UUID,
    status: str,
    actor_id: UUID,
    *,
    bump_flap: bool = False,
) -> None:
    connection.execute(
        text(
            """
            UPDATE events.correlation_groups SET
                status = :status,
                flap_count = flap_count + :bump,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "status": status,
            "bump": 1 if bump_flap else 0,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": group_id,
        },
    )


def _attach_member(
    connection: Connection,
    tenant_id: UUID,
    group_id: UUID,
    event_id: UUID,
    actor_id: UUID,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO events.group_members (tenant_id, group_id, event_id, added_at)
            VALUES (:tenant_id, :group_id, :event_id, now())
            ON CONFLICT (tenant_id, event_id) DO NOTHING
            """
        ),
        {"tenant_id": tenant_id, "group_id": group_id, "event_id": event_id},
    )
    connection.execute(
        text(
            """
            UPDATE events.normalized SET
                correlation_group_id = :group_id,
                suppressed = false,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "group_id": group_id,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": event_id,
        },
    )


def _emit(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    actor_id: UUID,
    event_type: str,
    group_id: UUID,
    display_id: str,
    correlation_id: UUID | None,
    action: str,
) -> None:
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action=action,
        resource_type="events.correlation_groups",
        resource_id=str(group_id),
        correlation_id=correlation_id,
        summary=f"{display_id} {event_type}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=event_type,
        aggregate_id=group_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "status": event_type.split(".", 1)[-1]},
        created_by=actor_id,
    )


def apply_correlation(
    connection: Connection,
    *,
    tenant_id: UUID,
    event: dict[str, Any],
    previous_status: str | None,
    actor: str,
    correlation_id: UUID | None,
) -> None:
    """Assign maintenance suppression and correlation groups."""
    actor_id = _actor_id(connection, actor)
    event_id = UUID(event["id"])
    identity = resource_identity(event.get("resource"))
    service_id = resource_service_id(event.get("resource"))
    observed_at = _as_utc(event.get("observed_at") or datetime.now(UTC))
    status = event["status"]

    existing_group = _member_group(connection, tenant_id, event_id)
    if existing_group is not None:
        if status == "cleared":
            if _open_members(connection, tenant_id, existing_group.id) == 0:
                if existing_group.status != "cleared":
                    _set_group_status(
                        connection, tenant_id, existing_group.id, "cleared", actor_id
                    )
                    _emit(
                        connection,
                        tenant_id=tenant_id,
                        actor=actor,
                        actor_id=actor_id,
                        event_type=CLEARED_TYPE,
                        group_id=existing_group.id,
                        display_id=existing_group.display_id,
                        correlation_id=correlation_id,
                        action="event.cleared",
                    )
        elif previous_status == "cleared":
            _set_group_status(
                connection,
                tenant_id,
                existing_group.id,
                "open",
                actor_id,
                bump_flap=True,
            )
            _emit(
                connection,
                tenant_id=tenant_id,
                actor=actor,
                actor_id=actor_id,
                event_type=CORRELATED_TYPE,
                group_id=existing_group.id,
                display_id=existing_group.display_id,
                correlation_id=correlation_id,
                action="event.correlated",
            )
        return

    window = _matching_window(
        connection,
        tenant_id,
        identity=identity,
        service_id=service_id,
        observed_at=observed_at,
    )
    if window is not None:
        _set_suppressed(connection, tenant_id, event_id, window.id, actor_id)
        return

    if status != "open":
        return

    topology_cache: dict[str, set[str]] = {}

    def _cached_topology(ident: str) -> set[str]:
        if ident not in topology_cache:
            topology_cache[ident] = _topology_identities(connection, tenant_id, ident)
        return topology_cache[ident]

    topology = _cached_topology(identity)
    key = correlation_key(event.get("labels"))
    cutoff = datetime.now(UTC) - timedelta(seconds=TIME_WINDOW_SECONDS)
    peers = connection.execute(
        text(
            """
            SELECT n.id, n.resource, n.labels, m.group_id, g.display_id, g.rule
            FROM events.normalized n
            JOIN events.group_members m
              ON m.tenant_id = n.tenant_id AND m.event_id = n.id
            JOIN events.correlation_groups g
              ON g.tenant_id = n.tenant_id AND g.id = m.group_id
            WHERE n.tenant_id = :tenant_id AND n.id <> :id
              AND n.suppressed = false AND n.last_seen >= :cutoff
            ORDER BY n.last_seen DESC
            """
        ),
        {"tenant_id": tenant_id, "id": event_id, "cutoff": cutoff},
    ).fetchall()
    for peer in peers:
        peer_resource = peer.resource
        if isinstance(peer_resource, str):
            peer_resource = json.loads(peer_resource)
        if not isinstance(peer_resource, dict):
            peer_resource = {}
        peer_labels = peer.labels
        if isinstance(peer_labels, str):
            peer_labels = json.loads(peer_labels)
        if not isinstance(peer_labels, dict):
            peer_labels = {}
        peer_identity = resource_identity(peer_resource)
        if should_correlate(
            identity=identity,
            peer_identity=peer_identity,
            topology=topology,
            key=key,
            peer_key=correlation_key(peer_labels),
            peer_topology=_cached_topology(peer_identity) if peer_identity else set(),
        ):
            _attach_member(connection, tenant_id, peer.group_id, event_id, actor_id)
            _set_group_status(connection, tenant_id, peer.group_id, "open", actor_id)
            _emit(
                connection,
                tenant_id=tenant_id,
                actor=actor,
                actor_id=actor_id,
                event_type=CORRELATED_TYPE,
                group_id=peer.group_id,
                display_id=peer.display_id,
                correlation_id=correlation_id,
                action="event.correlated",
            )
            return

    group_id = uuid4()
    display_id = _next_id(connection, tenant_id, "events.group_counters", "GRP")
    rule = "topology" if identity else "key" if key else "identity"
    connection.execute(
        text(
            """
            INSERT INTO events.correlation_groups (
                id, tenant_id, display_id, status, rule, flap_count,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, 'open', :rule, 0,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": group_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "rule": rule,
            "actor_id": actor_id,
        },
    )
    _attach_member(connection, tenant_id, group_id, event_id, actor_id)
    _emit(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        actor_id=actor_id,
        event_type=CORRELATED_TYPE,
        group_id=group_id,
        display_id=display_id,
        correlation_id=correlation_id,
        action="event.correlated",
    )


def split_correlation_group(
    connection: Connection,
    *,
    tenant_id: UUID,
    group_id: UUID,
    event_ids: list[UUID],
    actor: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    """Move events to a new group. The original incident is not deleted."""
    original = get_group(connection, tenant_id, group_id)
    if original is None:
        raise EventValidationError("correlation group not found")
    moving = [UUID(str(event_id)) for event_id in event_ids]
    if not moving:
        raise EventValidationError("event_ids is required to split a group")
    members = set(original.get("member_ids") or [])
    for event_id in moving:
        if str(event_id) not in members:
            raise EventValidationError("event is not a member of this group")
    actor_id = _actor_id(connection, actor)
    new_id = uuid4()
    display_id = _next_id(connection, tenant_id, "events.group_counters", "GRP")
    connection.execute(
        text(
            """
            INSERT INTO events.correlation_groups (
                id, tenant_id, display_id, status, rule, flap_count,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, 'open', 'split', 0,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": new_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "actor_id": actor_id,
        },
    )
    for event_id in moving:
        connection.execute(
            text(
                """
                DELETE FROM events.group_members
                WHERE tenant_id = :tenant_id AND event_id = :event_id
                """
            ),
            {"tenant_id": tenant_id, "event_id": event_id},
        )
        _attach_member(connection, tenant_id, new_id, event_id, actor_id)
    _emit(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        actor_id=actor_id,
        event_type=CORRELATED_TYPE,
        group_id=new_id,
        display_id=display_id,
        correlation_id=correlation_id,
        action="event.correlated",
    )
    created = get_group(connection, tenant_id, new_id)
    assert created is not None
    created["source_group_id"] = original["id"]
    created["source_incident_id"] = original.get("incident_id")
    return created
