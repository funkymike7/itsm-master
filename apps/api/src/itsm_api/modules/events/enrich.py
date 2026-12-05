"""Create one incident per correlation group and compute service health."""

from __future__ import annotations

import json
from collections import deque
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.cmdb.service import get_item, impact_graph
from itsm_api.modules.events.links import upsert_record_link
from itsm_api.modules.events.types import (
    CORRELATION_MAX_DEPTH,
    resource_identity,
    resource_service_id,
)
from itsm_api.modules.incidents.service import create_incident

_DOWN = frozenset({"critical", "major"})


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _load(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value:
        loaded = json.loads(value)
        return loaded if isinstance(loaded, dict) else {}
    return {}


def _item_by_external(
    connection: Connection, tenant_id: UUID, external_id: str
) -> dict[str, Any] | None:
    if not external_id:
        return None
    row = connection.execute(
        text(
            "SELECT id FROM cmdb.items "
            "WHERE tenant_id = :tenant_id AND external_id = :external_id "
            "ORDER BY created_at ASC LIMIT 1"
        ),
        {"tenant_id": tenant_id, "external_id": external_id},
    ).fetchone()
    if row is None:
        return None
    return get_item(connection, tenant_id, row.id)


def _neighbors(connection: Connection, tenant_id: UUID, item_id: UUID) -> list[UUID]:
    rows = connection.execute(
        text(
            """
            SELECT to_item_id AS nid FROM cmdb.relationships
            WHERE tenant_id = :tenant_id AND from_item_id = :id AND ended_at IS NULL
            UNION
            SELECT from_item_id AS nid FROM cmdb.relationships
            WHERE tenant_id = :tenant_id AND to_item_id = :id AND ended_at IS NULL
            """
        ),
        {"tenant_id": tenant_id, "id": item_id},
    ).fetchall()
    return [row.nid for row in rows]


def _related_service(
    connection: Connection, tenant_id: UUID, item: dict[str, Any]
) -> dict[str, Any] | None:
    found_app: dict[str, Any] | None = None
    if item.get("ci_class") == "business_service":
        return item
    if item.get("ci_class") == "application_service":
        found_app = item
    seen: set[UUID] = {UUID(item["id"])}
    queue: deque[tuple[UUID, int]] = deque([(UUID(item["id"]), 0)])
    while queue:
        nid, depth = queue.popleft()
        if depth >= CORRELATION_MAX_DEPTH:
            continue
        for neighbor in _neighbors(connection, tenant_id, nid):
            if neighbor in seen:
                continue
            seen.add(neighbor)
            related = get_item(connection, tenant_id, neighbor)
            if related is None:
                continue
            if related.get("ci_class") == "business_service":
                return related
            if related.get("ci_class") == "application_service" and found_app is None:
                found_app = related
            queue.append((neighbor, depth + 1))
    return found_app


def _severity_pair(severity: str) -> tuple[str, str]:
    if severity == "critical":
        return "critical", "high"
    if severity == "major":
        return "high", "high"
    if severity == "minor":
        return "medium", "medium"
    return "low", "low"


def _link_event(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    event_id: UUID,
    group_id: UUID,
    actor_id: UUID,
    actor: str,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO incident.event_links (
                tenant_id, incident_id, event_id, group_id, created_at, created_by
            )
            VALUES (
                :tenant_id, :incident_id, :event_id, :group_id, now(), :actor_id
            )
            ON CONFLICT (tenant_id, event_id) DO NOTHING
            """
        ),
        {
            "tenant_id": tenant_id,
            "incident_id": incident_id,
            "event_id": event_id,
            "group_id": group_id,
            "actor_id": actor_id,
        },
    )
    upsert_record_link(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        body={
            "event_id": str(event_id),
            "related_type": "INCIDENT",
            "related_id": str(incident_id),
            "relationship_type": "ASSOCIATED",
            "creation_method": "SYSTEM",
            "evidence": {"group_id": str(group_id)},
        },
    )


def _set_group_incident(
    connection: Connection, tenant_id: UUID, group_id: UUID, incident_id: UUID
) -> None:
    connection.execute(
        text(
            """
            UPDATE events.correlation_groups
            SET incident_id = :incident_id,
                updated_at = now(),
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :group_id AND incident_id IS NULL
            """
        ),
        {
            "incident_id": incident_id,
            "tenant_id": tenant_id,
            "group_id": group_id,
        },
    )


def _set_incident_uuids(
    connection: Connection,
    tenant_id: UUID,
    incident_id: UUID,
    *,
    configuration_item_uuid: UUID | None,
    service_uuid: UUID | None,
) -> None:
    connection.execute(
        text(
            """
            UPDATE incident.incidents SET
                configuration_item_uuid = COALESCE(configuration_item_uuid, :ci),
                service_uuid = COALESCE(service_uuid, :svc)
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "ci": configuration_item_uuid,
            "svc": service_uuid,
            "tenant_id": tenant_id,
            "id": incident_id,
        },
    )


def ensure_incident_for_event(
    connection: Connection,
    *,
    tenant_id: UUID,
    event: dict[str, Any],
    actor: str,
    correlation_id: UUID | None,
) -> None:
    """Create or reuse one incident for the event's correlation group. No state-machine change."""
    if event.get("suppressed") or event.get("status") != "open":
        return
    raw_group = event.get("correlation_group_id")
    if not raw_group:
        return
    group_id = UUID(str(raw_group))
    event_id = UUID(event["id"])
    actor_id = _actor_id(connection, actor)
    group = connection.execute(
        text(
            "SELECT id, incident_id FROM events.correlation_groups "
            "WHERE tenant_id = :tenant_id AND id = :id"
        ),
        {"tenant_id": tenant_id, "id": group_id},
    ).fetchone()
    if group is None:
        return
    if group.incident_id is not None:
        _link_event(
            connection,
            tenant_id=tenant_id,
            incident_id=group.incident_id,
            event_id=event_id,
            group_id=group_id,
            actor_id=actor_id,
            actor=actor,
        )
        return

    identity = resource_identity(event.get("resource"))
    hinted_service = resource_service_id(event.get("resource"))
    ci = _item_by_external(connection, tenant_id, identity)
    service = _related_service(connection, tenant_id, ci) if ci else None
    if service is None and hinted_service:
        service = _item_by_external(connection, tenant_id, hinted_service)
    impact, urgency = _severity_pair(str(event.get("severity") or "warning"))
    service_text = (
        str(service["external_id"])
        if service
        else hinted_service or None
    )
    created = create_incident(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        body={
            "summary": event.get("summary") or "Correlated event",
            "description": event.get("summary"),
            "source": "monitoring",
            "impact": impact,
            "urgency": urgency,
            "service_id": service_text,
            "configuration_item_id": identity or None,
        },
        idempotency_key=f"corr-group-{group_id}",
        correlation_id=correlation_id,
    )
    incident_id = UUID(created["id"])
    _set_group_incident(connection, tenant_id, group_id, incident_id)
    _set_incident_uuids(
        connection,
        tenant_id,
        incident_id,
        configuration_item_uuid=UUID(ci["id"]) if ci else None,
        service_uuid=UUID(service["id"]) if service else None,
    )
    _link_event(
        connection,
        tenant_id=tenant_id,
        incident_id=incident_id,
        event_id=event_id,
        group_id=group_id,
        actor_id=actor_id,
        actor=actor,
    )


def health_for_service(
    connection: Connection, tenant_id: UUID, item: dict[str, Any]
) -> dict[str, Any]:
    graph = impact_graph(
        connection, tenant_id, UUID(item["id"]), max_depth=CORRELATION_MAX_DEPTH
    )
    identities = {item.get("external_id") or ""}
    for node in graph["nodes"]:
        related = get_item(connection, tenant_id, UUID(node["id"]))
        if related and related.get("external_id"):
            identities.add(str(related["external_id"]))
    rows = connection.execute(
        text(
            """
            SELECT severity, resource FROM events.normalized
            WHERE tenant_id = :tenant_id AND status = 'open' AND suppressed = false
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchall()
    matched: list[str] = []
    svc = item.get("external_id") or ""
    for row in rows:
        resource = _load(row.resource)
        ident = resource_identity(resource)
        if ident in identities or ident == svc:
            matched.append(str(row.severity))
    if any(sev in _DOWN for sev in matched):
        status = "down"
    elif matched:
        status = "degraded"
    else:
        status = "ok"
    return {
        "id": item["id"],
        "display_id": item["display_id"],
        "name": item["name"],
        "ci_class": item["ci_class"],
        "status": status,
        "basis": "events",
        "detail": f"{len(matched)} open correlated event(s) on the service topology.",
        "open_event_count": len(matched),
        "max_depth": CORRELATION_MAX_DEPTH,
    }
