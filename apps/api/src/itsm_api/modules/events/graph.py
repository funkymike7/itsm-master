"""Event-to-event graph. Many-to-many typed edges. No parent ID as authority."""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.events.types import EventValidationError

EDGE_STATUSES = (
    "PROPOSED",
    "ACTIVE",
    "VALIDATED",
    "REJECTED",
    "EXPIRED",
    "INVALIDATED",
    "ARCHIVED",
)
CREATION_METHODS = ("MANUAL", "SYSTEM", "SEED")
MAX_TRAVERSAL_DEPTH = 4
MAX_TRAVERSAL_NODES = 200


class GraphValidationError(EventValidationError):
    """Relationship body or graph constraint is not valid."""

    def __init__(self, message: str, *, code: str = "invalid_relationship") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class EdgeType:
    name: str
    direction: str
    inverse: str | None
    cycle_class: str | None


EDGE_TYPES: dict[str, EdgeType] = {
    "PARENT_OF": EdgeType("PARENT_OF", "DIRECTED", "CHILD_OF", "hierarchy"),
    "CAUSES": EdgeType("CAUSES", "DIRECTED", "CAUSED_BY", "causal"),
    "POTENTIALLY_CAUSES": EdgeType(
        "POTENTIALLY_CAUSES", "DIRECTED", "POTENTIALLY_CAUSED_BY", "causal"
    ),
    "SYMPTOM_OF": EdgeType("SYMPTOM_OF", "DIRECTED", None, "causal"),
    "ROOT_CAUSE_OF": EdgeType("ROOT_CAUSE_OF", "DIRECTED", None, "causal"),
    "CORRELATED_WITH": EdgeType("CORRELATED_WITH", "SYMMETRIC", None, None),
    "DUPLICATE_OF": EdgeType("DUPLICATE_OF", "SYMMETRIC", None, None),
    "DEPENDS_ON": EdgeType("DEPENDS_ON", "DIRECTED", None, "hierarchy"),
    "PRECEDES": EdgeType("PRECEDES", "DIRECTED", "FOLLOWS", "temporal"),
    "RECURRENCE_OF": EdgeType("RECURRENCE_OF", "DIRECTED", None, "temporal"),
    "ESCALATION_OF": EdgeType("ESCALATION_OF", "DIRECTED", None, "temporal"),
    "RECOVERY_OF": EdgeType("RECOVERY_OF", "DIRECTED", None, "temporal"),
    "CONTRIBUTES_TO": EdgeType("CONTRIBUTES_TO", "DIRECTED", None, "causal"),
    "RELATED_CHANGE": EdgeType("RELATED_CHANGE", "DIRECTED", None, None),
    "SAME_RESOURCE": EdgeType("SAME_RESOURCE", "SYMMETRIC", None, None),
    "SAME_SERVICE": EdgeType("SAME_SERVICE", "SYMMETRIC", None, None),
    "SAME_TRANSACTION": EdgeType("SAME_TRANSACTION", "SYMMETRIC", None, None),
    "SAME_FAILURE_DOMAIN": EdgeType("SAME_FAILURE_DOMAIN", "SYMMETRIC", None, None),
    "MANUALLY_RELATED": EdgeType("MANUALLY_RELATED", "SYMMETRIC", None, None),
}

INVERSE_LABELS = {
    spec.inverse: spec.name for spec in EDGE_TYPES.values() if spec.inverse is not None
}


def canonicalize_endpoints(
    source_event_id: UUID, target_event_id: UUID, spec: EdgeType
) -> tuple[UUID, UUID]:
    if spec.direction == "SYMMETRIC" and source_event_id > target_event_id:
        return target_event_id, source_event_id
    return source_event_id, target_event_id


def inverse_view_type(stored_type: str) -> str:
    spec = EDGE_TYPES.get(stored_type)
    if spec is None:
        return stored_type
    return spec.inverse or stored_type


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _jsonable(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    return value


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _next_display(connection: Connection, tenant_id: UUID, table: str, prefix: str) -> str:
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


def _require_event(connection: Connection, tenant_id: UUID, event_id: UUID) -> Any:
    row = connection.execute(
        text(
            """
            SELECT id, display_id, summary, severity, status
            FROM events.normalized
            WHERE tenant_id = :tenant_id AND id = :id
            FOR SHARE
            """
        ),
        {"tenant_id": tenant_id, "id": event_id},
    ).fetchone()
    if row is None:
        raise GraphValidationError("Event not found in this tenant", code="event_not_found")
    return row


def _parse_uuid(value: Any, *, field: str) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except (TypeError, ValueError) as exc:
        raise GraphValidationError(f"{field} is not a UUID", code="invalid_relationship") from exc


def _score(value: Any, *, field: str) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value))
    except Exception as exc:
        raise GraphValidationError(f"{field} must be numeric", code="invalid_relationship") from exc
    if number < 0 or number > 100:
        raise GraphValidationError(
            f"{field} must be between 0 and 100", code="invalid_relationship"
        )
    return number


def _relationship_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "source_event_id": str(row.source_event_id),
        "target_event_id": str(row.target_event_id),
        "relationship_type": row.relationship_type,
        "direction": row.direction,
        "status": row.status,
        "confidence": float(row.confidence) if row.confidence is not None else None,
        "evidence_coverage": (
            float(row.evidence_coverage) if row.evidence_coverage is not None else None
        ),
        "reason": row.reason,
        "evidence": row.evidence if isinstance(row.evidence, dict) else {},
        "correlation_group_id": (
            str(row.correlation_group_id) if row.correlation_group_id else None
        ),
        "creation_method": row.creation_method,
        "revision": int(row.revision),
        "record_version": int(row.revision),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _append_revision(
    connection: Connection,
    *,
    tenant_id: UUID,
    relationship_id: UUID,
    revision: int,
    snapshot: dict[str, Any],
    actor_id: UUID,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO events.relationship_revisions (
                tenant_id, relationship_id, revision, snapshot, created_at, created_by
            )
            VALUES (
                :tenant_id, :relationship_id, :revision, CAST(:snapshot AS jsonb),
                now(), :created_by
            )
            """
        ),
        {
            "tenant_id": tenant_id,
            "relationship_id": relationship_id,
            "revision": revision,
            "snapshot": json.dumps(_jsonable(snapshot)),
            "created_by": actor_id,
        },
    )


def find_live_edge(
    connection: Connection,
    tenant_id: UUID,
    source_event_id: UUID,
    target_event_id: UUID,
    relationship_type: str,
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, tenant_id, display_id, source_event_id, target_event_id,
                   relationship_type, direction, status, confidence, evidence_coverage,
                   reason, evidence, correlation_group_id, creation_method, revision,
                   created_at, updated_at
            FROM events.relationships
            WHERE tenant_id = :tenant_id
              AND source_event_id = :source_event_id
              AND target_event_id = :target_event_id
              AND relationship_type = :relationship_type
              AND status IN ('PROPOSED', 'ACTIVE', 'VALIDATED')
            """
        ),
        {
            "tenant_id": tenant_id,
            "source_event_id": source_event_id,
            "target_event_id": target_event_id,
            "relationship_type": relationship_type,
        },
    ).fetchone()
    return _relationship_payload(row) if row else None


def _cycle_class_types(cycle_class: str) -> tuple[str, ...]:
    return tuple(name for name, spec in EDGE_TYPES.items() if spec.cycle_class == cycle_class)


def would_create_cycle(
    connection: Connection,
    tenant_id: UUID,
    source_event_id: UUID,
    target_event_id: UUID,
    cycle_class: str,
) -> bool:
    """True if adding source -> target closes a directed cycle in cycle_class."""
    types = _cycle_class_types(cycle_class)
    visited: set[UUID] = set()
    queue: deque[UUID] = deque([target_event_id])
    while queue:
        current = queue.popleft()
        if current == source_event_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        rows = connection.execute(
            text(
                """
                SELECT target_event_id
                FROM events.relationships
                WHERE tenant_id = :tenant_id
                  AND source_event_id = :source_event_id
                  AND relationship_type = ANY(CAST(:types AS text[]))
                  AND status IN ('PROPOSED', 'ACTIVE', 'VALIDATED')
                """
            ),
            {
                "tenant_id": tenant_id,
                "source_event_id": current,
                "types": list(types),
            },
        ).fetchall()
        for row in rows:
            peer = row.target_event_id
            if peer not in visited:
                queue.append(peer)
    return False


def create_relationship(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    """Insert a typed edge. Identification scores are not consulted."""
    raw_type = str(body.get("relationship_type") or "").strip().upper()
    spec = EDGE_TYPES.get(raw_type)
    if spec is None:
        raise GraphValidationError(
            "relationship_type is not a canonical edge type", code="unknown_type"
        )
    source_event_id = _parse_uuid(body.get("source_event_id"), field="source_event_id")
    target_event_id = _parse_uuid(body.get("target_event_id"), field="target_event_id")
    source_event_id, target_event_id = canonicalize_endpoints(
        source_event_id, target_event_id, spec
    )
    if source_event_id == target_event_id:
        raise GraphValidationError("Self-edges are not allowed", code="self_edge")
    status = str(body.get("status") or "ACTIVE").strip().upper()
    if status not in EDGE_STATUSES:
        raise GraphValidationError("status is not a valid edge state", code="invalid_status")
    method = str(body.get("creation_method") or "MANUAL").strip().upper()
    if method not in CREATION_METHODS:
        raise GraphValidationError("creation_method is invalid", code="invalid_relationship")
    evidence = body.get("evidence") if isinstance(body.get("evidence"), dict) else {}
    group_id = body.get("correlation_group_id")
    correlation_group_id = _parse_uuid(group_id, field="correlation_group_id") if group_id else None
    confidence = _score(body.get("confidence"), field="confidence")
    coverage = _score(body.get("evidence_coverage"), field="evidence_coverage")

    _require_event(connection, tenant_id, source_event_id)
    _require_event(connection, tenant_id, target_event_id)

    if spec.cycle_class:
        connection.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"{tenant_id}:{spec.cycle_class}"},
        )
        if would_create_cycle(
            connection, tenant_id, source_event_id, target_event_id, spec.cycle_class
        ):
            raise GraphValidationError(
                f"{spec.cycle_class} cycle is not allowed",
                code="causal_cycle" if spec.cycle_class == "causal" else "cycle",
            )

    existing = find_live_edge(
        connection, tenant_id, source_event_id, target_event_id, spec.name
    )
    if existing is not None:
        raise GraphValidationError("Duplicate live edge", code="duplicate_live_edge")

    actor_id = _actor_id(connection, actor)
    relationship_id = uuid4()
    display_id = _next_display(
        connection, tenant_id, "events.relationship_counters", "REL"
    )
    now = datetime.now(UTC)
    try:
        connection.execute(
            text(
                """
                INSERT INTO events.relationships (
                    id, tenant_id, display_id, source_event_id, target_event_id,
                    relationship_type, direction, status, confidence, evidence_coverage,
                    reason, evidence, correlation_group_id, creation_method, revision,
                    created_at, created_by, updated_at, updated_by
                )
                VALUES (
                    :id, :tenant_id, :display_id, :source_event_id, :target_event_id,
                    :relationship_type, :direction, :status, :confidence, :evidence_coverage,
                    :reason, CAST(:evidence AS jsonb), :correlation_group_id, :creation_method,
                    1, :created_at, :created_by, :updated_at, :updated_by
                )
                """
            ),
            {
                "id": relationship_id,
                "tenant_id": tenant_id,
                "display_id": display_id,
                "source_event_id": source_event_id,
                "target_event_id": target_event_id,
                "relationship_type": spec.name,
                "direction": spec.direction,
                "status": status,
                "confidence": confidence,
                "evidence_coverage": coverage,
                "reason": body.get("reason"),
                "evidence": json.dumps(evidence),
                "correlation_group_id": correlation_group_id,
                "creation_method": method,
                "created_at": now,
                "created_by": actor_id,
                "updated_at": now,
                "updated_by": actor_id,
            },
        )
    except IntegrityError as exc:
        message = str(exc.orig) if getattr(exc, "orig", None) is not None else str(exc)
        if "events_rel_live_uidx" in message:
            raise GraphValidationError("Duplicate live edge", code="duplicate_live_edge") from exc
        if "events_rel_self_chk" in message:
            raise GraphValidationError("Self-edges are not allowed", code="self_edge") from exc
        raise GraphValidationError(
            "Event not found in this tenant", code="event_not_found"
        ) from exc

    payload = get_relationship(connection, tenant_id, relationship_id)
    assert payload is not None
    _append_revision(
        connection,
        tenant_id=tenant_id,
        relationship_id=relationship_id,
        revision=1,
        snapshot=payload,
        actor_id=actor_id,
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="event.relationship.created",
        resource_type="event_relationship",
        resource_id=str(relationship_id),
        correlation_id=correlation_id,
        summary=f"{spec.name} {display_id}",
        created_by=actor_id,
    )
    return payload


def get_relationship(
    connection: Connection, tenant_id: UUID, relationship_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, tenant_id, display_id, source_event_id, target_event_id,
                   relationship_type, direction, status, confidence, evidence_coverage,
                   reason, evidence, correlation_group_id, creation_method, revision,
                   created_at, updated_at
            FROM events.relationships
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": relationship_id},
    ).fetchone()
    return _relationship_payload(row) if row else None


def list_relationship_views(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT id, tenant_id, display_id, source_event_id, target_event_id,
                   relationship_type, direction, status, confidence, evidence_coverage,
                   reason, evidence, correlation_group_id, creation_method, revision,
                   created_at, updated_at
            FROM events.relationships
            WHERE tenant_id = :tenant_id
              AND status IN ('PROPOSED', 'ACTIVE', 'VALIDATED')
              AND (source_event_id = :event_id OR target_event_id = :event_id)
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).fetchall()
    views: list[dict[str, Any]] = []
    for row in rows:
        stored = _relationship_payload(row)
        incoming = row.target_event_id == event_id and row.source_event_id != event_id
        view_type = inverse_view_type(row.relationship_type) if incoming else row.relationship_type
        stored["view_type"] = view_type
        stored["derived_inverse"] = bool(incoming and view_type != row.relationship_type)
        stored["peer_event_id"] = (
            str(row.source_event_id) if incoming else str(row.target_event_id)
        )
        views.append(stored)
    return views


def _event_stub(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, display_id, summary, severity, status
            FROM events.normalized
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": event_id},
    ).fetchone()
    if row is None:
        return None
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "summary": row.summary,
        "severity": row.severity,
        "status": row.status,
    }


def traverse_neighborhood(
    connection: Connection,
    tenant_id: UUID,
    event_id: UUID,
    *,
    max_depth: int = MAX_TRAVERSAL_DEPTH,
    max_nodes: int = MAX_TRAVERSAL_NODES,
) -> dict[str, Any]:
    depth = max(0, min(int(max_depth), MAX_TRAVERSAL_DEPTH))
    cap = max(1, min(int(max_nodes), MAX_TRAVERSAL_NODES))
    visited: set[UUID] = {event_id}
    queue: deque[tuple[UUID, int]] = deque([(event_id, 0)])
    edge_keys: set[str] = set()
    edges: list[dict[str, Any]] = []
    truncated = False
    while queue:
        current, hop = queue.popleft()
        rows = connection.execute(
            text(
                """
                SELECT id, display_id, source_event_id, target_event_id,
                       relationship_type, direction, status
                FROM events.relationships
                WHERE tenant_id = :tenant_id
                  AND status IN ('PROPOSED', 'ACTIVE', 'VALIDATED')
                  AND (source_event_id = :event_id OR target_event_id = :event_id)
                """
            ),
            {"tenant_id": tenant_id, "event_id": current},
        ).fetchall()
        for row in rows:
            key = str(row.id)
            if key not in edge_keys:
                edge_keys.add(key)
                edges.append(
                    {
                        "id": str(row.id),
                        "display_id": row.display_id,
                        "source_event_id": str(row.source_event_id),
                        "target_event_id": str(row.target_event_id),
                        "relationship_type": row.relationship_type,
                        "direction": row.direction,
                        "status": row.status,
                        "inverse_view_type": inverse_view_type(row.relationship_type),
                    }
                )
            peer = (
                row.target_event_id
                if row.source_event_id == current
                else row.source_event_id
            )
            if peer in visited:
                continue
            if hop >= depth or len(visited) >= cap:
                truncated = True
                continue
            visited.add(peer)
            queue.append((peer, hop + 1))
    nodes = []
    for node_id in visited:
        stub = _event_stub(connection, tenant_id, node_id)
        if stub is not None:
            nodes.append(stub)
    nodes.sort(key=lambda item: item["display_id"])
    kept = {str(node_id) for node_id in visited}
    edges = [
        edge
        for edge in edges
        if edge["source_event_id"] in kept and edge["target_event_id"] in kept
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "truncated": truncated,
        "max_depth": depth,
        "max_nodes": cap,
        "visited_count": len(visited),
    }


def create_graph_group(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body = body or {}
    actor_id = _actor_id(connection, actor)
    group_id = uuid4()
    display_id = _next_display(connection, tenant_id, "events.graph_group_counters", "GGRP")
    now = datetime.now(UTC)
    connection.execute(
        text(
            """
            INSERT INTO events.graph_groups (
                id, tenant_id, display_id, status, label, candidate_roots,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :status, :label, CAST(:roots AS jsonb),
                :created_at, :created_by, :updated_at, :updated_by, 1
            )
            """
        ),
        {
            "id": group_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "status": str(body.get("status") or "open"),
            "label": body.get("label"),
            "roots": json.dumps(body.get("candidate_roots") or []),
            "created_at": now,
            "created_by": actor_id,
            "updated_at": now,
            "updated_by": actor_id,
        },
    )
    payload = get_graph_group(connection, tenant_id, group_id)
    assert payload is not None
    return payload


def get_graph_group(
    connection: Connection, tenant_id: UUID, group_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, tenant_id, display_id, status, label, candidate_roots,
                   created_at, updated_at, record_version
            FROM events.graph_groups
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": group_id},
    ).fetchone()
    if row is None:
        return None
    members = [
        str(item[0])
        for item in connection.execute(
            text(
                """
                SELECT event_id FROM events.graph_group_members
                WHERE tenant_id = :tenant_id AND group_id = :id
                ORDER BY added_at ASC
                """
            ),
            {"tenant_id": tenant_id, "id": group_id},
        ).fetchall()
    ]
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "status": row.status,
        "label": row.label,
        "candidate_roots": row.candidate_roots if isinstance(row.candidate_roots, list) else [],
        "member_ids": members,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def add_graph_group_member(
    connection: Connection,
    *,
    tenant_id: UUID,
    group_id: UUID,
    event_id: UUID,
    actor: str,
) -> None:
    _require_event(connection, tenant_id, event_id)
    group = get_graph_group(connection, tenant_id, group_id)
    if group is None:
        raise GraphValidationError("Graph group not found", code="group_not_found")
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            INSERT INTO events.graph_group_members (
                tenant_id, group_id, event_id, added_at, added_by
            )
            VALUES (:tenant_id, :group_id, :event_id, now(), :added_by)
            ON CONFLICT (tenant_id, group_id, event_id) DO NOTHING
            """
        ),
        {
            "tenant_id": tenant_id,
            "group_id": group_id,
            "event_id": event_id,
            "added_by": actor_id,
        },
    )


def list_graph_groups_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT g.id, g.display_id, g.status, g.label
            FROM events.graph_group_members m
            JOIN events.graph_groups g
              ON g.tenant_id = m.tenant_id AND g.id = m.group_id
            WHERE m.tenant_id = :tenant_id AND m.event_id = :event_id
            ORDER BY g.display_id ASC
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).fetchall()
    return [
        {
            "id": str(row.id),
            "display_id": row.display_id,
            "status": row.status,
            "label": row.label,
            "kind": "graph",
        }
        for row in rows
    ]


def graph_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any]:
    relationships = list_relationship_views(connection, tenant_id, event_id)
    neighborhood = traverse_neighborhood(connection, tenant_id, event_id)
    groups = list_graph_groups_for_event(connection, tenant_id, event_id)
    legacy = connection.execute(
        text(
            """
            SELECT correlation_group_id
            FROM events.normalized
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": event_id},
    ).fetchone()
    if legacy is not None and legacy.correlation_group_id is not None:
        groups = [
            {
                "id": str(legacy.correlation_group_id),
                "display_id": None,
                "status": None,
                "label": "legacy correlation group",
                "kind": "legacy",
            },
            *groups,
        ]
    return {
        "relationships": relationships,
        "neighborhood": neighborhood,
        "correlation_groups": groups,
    }
