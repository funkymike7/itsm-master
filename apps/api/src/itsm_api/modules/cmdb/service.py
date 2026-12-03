"""CMDB writes share a transaction with audit and outbox."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.cmdb.types import (
    CI_CLASSES,
    DEFAULT_MAX_DEPTH,
    HIERARCHICAL_TYPES,
    IMPACT_INBOUND,
    IMPACT_OUTBOUND,
    LIFECYCLES,
    RECONCILIATION_STATUSES,
    RELATIONSHIP_TYPES,
    SERVICE_CLASSES,
    CmdbValidationError,
    CycleError,
    DuplicateIdentityError,
    VersionConflict,
    clamp_depth,
    source_rank,
)
from itsm_api.modules.outbox.service import enqueue

ITEM_CREATED = "cmdb.item_created"
RELATIONSHIP_CREATED = "cmdb.relationship_created"

_ITEM_SELECT = """
    SELECT id, tenant_id, display_id, name, ci_class, source, external_id,
           environment, owner, lifecycle, version, last_seen, confidence,
           reconciliation_status, attributes, created_at, updated_at, record_version
    FROM cmdb.items
"""

_REL_SELECT = """
    SELECT id, tenant_id, display_id, from_item_id, to_item_id, rel_type, source,
           ended_at, created_at, updated_at, record_version
    FROM cmdb.relationships
"""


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


def item_payload(row: Any) -> dict[str, Any]:
    last_seen = row.last_seen
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "name": row.name,
        "ci_class": row.ci_class,
        "source": row.source,
        "external_id": row.external_id,
        "environment": row.environment,
        "owner": row.owner,
        "lifecycle": row.lifecycle,
        "version": row.version,
        "last_seen": last_seen.isoformat() if last_seen is not None else None,
        "confidence": float(row.confidence),
        "reconciliation_status": row.reconciliation_status,
        "attributes": _load(row.attributes),
        "record_version": int(row.record_version),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def relationship_payload(row: Any) -> dict[str, Any]:
    ended = row.ended_at
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "from_item_id": str(row.from_item_id),
        "to_item_id": str(row.to_item_id),
        "rel_type": row.rel_type,
        "source": row.source,
        "ended_at": ended.isoformat() if ended is not None else None,
        "record_version": int(row.record_version),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def get_item(connection: Connection, tenant_id: UUID, item_id: UUID) -> dict[str, Any] | None:
    row = connection.execute(
        text(_ITEM_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": item_id},
    ).fetchone()
    if row is None:
        return None
    return item_payload(row)


def get_relationship(
    connection: Connection, tenant_id: UUID, relationship_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_REL_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": relationship_id},
    ).fetchone()
    if row is None:
        return None
    return relationship_payload(row)


def list_items(
    connection: Connection,
    tenant_id: UUID,
    *,
    after: UUID | None,
    limit: int,
    ci_class: str | None = None,
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if ci_class:
        clauses.append("ci_class = :ci_class")
        params["ci_class"] = ci_class
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _ITEM_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def list_relationships(
    connection: Connection,
    tenant_id: UUID,
    *,
    after: UUID | None,
    limit: int,
    from_item_id: UUID | None = None,
    include_ended: bool = False,
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if from_item_id is not None:
        clauses.append("from_item_id = :from_item_id")
        params["from_item_id"] = from_item_id
    if not include_ended:
        clauses.append("ended_at IS NULL")
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _REL_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return list(connection.execute(text(sql), params).fetchall())


def find_item_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT item_id FROM cmdb.idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_item(connection, tenant_id, row.item_id)


def find_relationship_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT relationship_id FROM cmdb.relationship_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_relationship(connection, tenant_id, row.relationship_id)


def _would_cycle(
    connection: Connection,
    tenant_id: UUID,
    from_item_id: UUID,
    to_item_id: UUID,
    rel_type: str,
) -> bool:
    if rel_type not in HIERARCHICAL_TYPES:
        return False
    if from_item_id == to_item_id:
        return True
    seen: set[UUID] = set()
    stack = [to_item_id]
    while stack:
        current = stack.pop()
        if current == from_item_id:
            return True
        if current in seen:
            continue
        seen.add(current)
        rows = connection.execute(
            text(
                """
                SELECT to_item_id FROM cmdb.relationships
                WHERE tenant_id = :tenant_id AND from_item_id = :from_id
                  AND rel_type = :rel_type AND ended_at IS NULL
                """
            ),
            {"tenant_id": tenant_id, "from_id": current, "rel_type": rel_type},
        ).fetchall()
        for row in rows:
            stack.append(row.to_item_id)
    return False


def create_item(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    existing = find_item_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing
    name = str(body.get("name") or "").strip()
    if not name:
        raise CmdbValidationError("name is required")
    ci_class = str(body.get("ci_class") or body.get("class") or "").strip()
    if ci_class not in CI_CLASSES:
        raise CmdbValidationError("ci_class is required")
    source = str(body.get("source") or "manual").strip() or "manual"
    external_id = str(body.get("external_id") or "").strip()
    if not external_id:
        raise CmdbValidationError("external_id is required")
    dup = connection.execute(
        text(
            """
            SELECT id FROM cmdb.items
            WHERE tenant_id = :tenant_id AND source = :source AND external_id = :external_id
            """
        ),
        {"tenant_id": tenant_id, "source": source, "external_id": external_id},
    ).fetchone()
    if dup is not None:
        raise DuplicateIdentityError("source and external_id already exist for this tenant")
    lifecycle = str(body.get("lifecycle") or "in_service").strip()
    if lifecycle not in LIFECYCLES:
        raise CmdbValidationError("lifecycle is invalid")
    status = str(body.get("reconciliation_status") or "ok").strip()
    if status not in RECONCILIATION_STATUSES:
        raise CmdbValidationError("reconciliation_status is invalid")
    peers = connection.execute(
        text(
            """
            SELECT source FROM cmdb.items
            WHERE tenant_id = :tenant_id AND external_id = :external_id
            """
        ),
        {"tenant_id": tenant_id, "external_id": external_id},
    ).fetchall()
    if any(source_rank(source) < source_rank(row.source) for row in peers):
        status = "conflict"
    actor_id = _actor_id(connection, actor)
    item_id = uuid4()
    display_id = _next_id(connection, tenant_id, "cmdb.display_counters", "CI")
    confidence = body.get("confidence", 1)
    try:
        confidence_n = float(confidence)
    except (TypeError, ValueError) as exc:
        raise CmdbValidationError("confidence must be a number") from exc
    connection.execute(
        text(
            """
            INSERT INTO cmdb.items (
                id, tenant_id, display_id, name, ci_class, source, external_id,
                environment, owner, lifecycle, version, last_seen, confidence,
                reconciliation_status, attributes,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :name, :ci_class, :source, :external_id,
                :environment, :owner, :lifecycle, :version, now(), :confidence,
                :status, CAST(:attributes AS jsonb),
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": item_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "name": name,
            "ci_class": ci_class,
            "source": source,
            "external_id": external_id,
            "environment": body.get("environment"),
            "owner": body.get("owner") or actor,
            "lifecycle": lifecycle,
            "version": body.get("version"),
            "confidence": confidence_n,
            "status": status,
            "attributes": _dump(body.get("attributes") or {}),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO cmdb.idempotency_keys (tenant_id, key, item_id, created_at)
            VALUES (:tenant_id, :key, :item_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "item_id": item_id},
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="cmdb.item_created",
        resource_type="cmdb.items",
        resource_id=str(item_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=ITEM_CREATED,
        aggregate_id=item_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "ci_class": ci_class},
        created_by=actor_id,
    )
    created = get_item(connection, tenant_id, item_id)
    assert created is not None
    return created


def update_item(
    connection: Connection,
    *,
    tenant_id: UUID,
    item_id: UUID,
    actor: str,
    body: dict[str, Any],
    expected_version: int,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_ITEM_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": item_id},
    ).fetchone()
    if current is None:
        raise LookupError("item not found")
    if int(current.record_version) != expected_version:
        raise VersionConflict(int(current.record_version))
    incoming_source = str(body["source"]).strip() if "source" in body else current.source
    lower_precedence = source_rank(incoming_source) < source_rank(current.source)
    actor_id = _actor_id(connection, actor)
    if lower_precedence:
        name = current.name
        ci_class = current.ci_class
        source = current.source
        external_id = current.external_id
        environment = current.environment
        owner = current.owner
        lifecycle = current.lifecycle
        version = current.version
        confidence = current.confidence
        attributes = _load(current.attributes)
        status = "conflict"
    else:
        name = str(body["name"]).strip() if "name" in body else current.name
        if not name:
            raise CmdbValidationError("name is required")
        ci_class = str(body["ci_class"]).strip() if "ci_class" in body else current.ci_class
        if ci_class not in CI_CLASSES:
            raise CmdbValidationError("ci_class is invalid")
        source = incoming_source
        external_id = (
            str(body["external_id"]).strip() if "external_id" in body else current.external_id
        )
        if not external_id:
            raise CmdbValidationError("external_id is required")
        environment = body["environment"] if "environment" in body else current.environment
        owner = body["owner"] if "owner" in body else current.owner
        lifecycle = str(body["lifecycle"]).strip() if "lifecycle" in body else current.lifecycle
        if lifecycle not in LIFECYCLES:
            raise CmdbValidationError("lifecycle is invalid")
        version = body["version"] if "version" in body else current.version
        if "confidence" in body:
            try:
                confidence = float(body["confidence"])
            except (TypeError, ValueError) as exc:
                raise CmdbValidationError("confidence must be a number") from exc
        else:
            confidence = current.confidence
        attributes = body["attributes"] if "attributes" in body else _load(current.attributes)
        status = (
            str(body["reconciliation_status"]).strip()
            if "reconciliation_status" in body
            else current.reconciliation_status
        )
        if status not in RECONCILIATION_STATUSES:
            raise CmdbValidationError("reconciliation_status is invalid")
        if lifecycle == "stale":
            status = "stale"
    connection.execute(
        text(
            """
            UPDATE cmdb.items SET
                name = :name,
                ci_class = :ci_class,
                source = :source,
                external_id = :external_id,
                environment = :environment,
                owner = :owner,
                lifecycle = :lifecycle,
                version = :version,
                last_seen = now(),
                confidence = :confidence,
                reconciliation_status = :status,
                attributes = CAST(:attributes AS jsonb),
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id AND record_version = :version_n
            """
        ),
        {
            "name": name,
            "ci_class": ci_class,
            "source": source,
            "external_id": external_id,
            "environment": environment,
            "owner": owner,
            "lifecycle": lifecycle,
            "version": version,
            "confidence": confidence,
            "status": status,
            "attributes": _dump(attributes),
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": item_id,
            "version_n": expected_version,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="cmdb.item_updated",
        resource_type="cmdb.items",
        resource_id=str(item_id),
        correlation_id=correlation_id,
        summary=f"Updated {current.display_id}",
        created_by=actor_id,
    )
    updated = get_item(connection, tenant_id, item_id)
    assert updated is not None
    return updated


def create_relationship(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    existing = find_relationship_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing
    rel_type = str(body.get("rel_type") or body.get("type") or "").strip()
    if rel_type not in RELATIONSHIP_TYPES:
        raise CmdbValidationError("rel_type is required")
    try:
        from_item_id = UUID(str(body.get("from_item_id")))
        to_item_id = UUID(str(body.get("to_item_id")))
    except (ValueError, TypeError) as exc:
        raise CmdbValidationError("from_item_id and to_item_id are required") from exc
    src = get_item(connection, tenant_id, from_item_id)
    dst = get_item(connection, tenant_id, to_item_id)
    if src is None or dst is None:
        raise LookupError("item not found")
    if _would_cycle(connection, tenant_id, from_item_id, to_item_id, rel_type):
        raise CycleError("relationship would form a cycle")
    dup = connection.execute(
        text(
            """
            SELECT id FROM cmdb.relationships
            WHERE tenant_id = :tenant_id AND from_item_id = :from_id
              AND to_item_id = :to_id AND rel_type = :rel_type AND ended_at IS NULL
            """
        ),
        {
            "tenant_id": tenant_id,
            "from_id": from_item_id,
            "to_id": to_item_id,
            "rel_type": rel_type,
        },
    ).fetchone()
    if dup is not None:
        raise DuplicateIdentityError("active relationship already exists")
    actor_id = _actor_id(connection, actor)
    rel_id = uuid4()
    display_id = _next_id(connection, tenant_id, "cmdb.relationship_counters", "REL")
    source = body.get("source")
    connection.execute(
        text(
            """
            INSERT INTO cmdb.relationships (
                id, tenant_id, display_id, from_item_id, to_item_id, rel_type, source,
                ended_at, created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :from_id, :to_id, :rel_type, :source,
                NULL, now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": rel_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "from_id": from_item_id,
            "to_id": to_item_id,
            "rel_type": rel_type,
            "source": source,
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO cmdb.relationship_history (
                id, tenant_id, relationship_id, from_item_id, to_item_id, rel_type,
                source, valid_from, valid_to, recorded_at, recorded_by
            )
            VALUES (
                :hid, :tenant_id, :rel_id, :from_id, :to_id, :rel_type,
                :source, now(), NULL, now(), :actor_id
            )
            """
        ),
        {
            "hid": uuid4(),
            "tenant_id": tenant_id,
            "rel_id": rel_id,
            "from_id": from_item_id,
            "to_id": to_item_id,
            "rel_type": rel_type,
            "source": source,
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO cmdb.relationship_idempotency_keys
                (tenant_id, key, relationship_id, created_at)
            VALUES (:tenant_id, :key, :rel_id, now())
            """
        ),
        {"tenant_id": tenant_id, "key": idempotency_key, "rel_id": rel_id},
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="cmdb.relationship_created",
        resource_type="cmdb.relationships",
        resource_id=str(rel_id),
        correlation_id=correlation_id,
        summary=f"Created {display_id}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=RELATIONSHIP_CREATED,
        aggregate_id=rel_id,
        correlation_id=correlation_id,
        payload={
            "display_id": display_id,
            "rel_type": rel_type,
            "from_item_id": str(from_item_id),
            "to_item_id": str(to_item_id),
        },
        created_by=actor_id,
    )
    created = get_relationship(connection, tenant_id, rel_id)
    assert created is not None
    return created


def end_relationship(
    connection: Connection,
    *,
    tenant_id: UUID,
    relationship_id: UUID,
    actor: str,
    expected_version: int,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    current = connection.execute(
        text(_REL_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": relationship_id},
    ).fetchone()
    if current is None:
        raise LookupError("relationship not found")
    if int(current.record_version) != expected_version:
        raise VersionConflict(int(current.record_version))
    if current.ended_at is not None:
        return relationship_payload(current)
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE cmdb.relationships SET
                ended_at = now(),
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id AND record_version = :version
            """
        ),
        {
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": relationship_id,
            "version": expected_version,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO cmdb.relationship_history (
                id, tenant_id, relationship_id, from_item_id, to_item_id, rel_type,
                source, valid_from, valid_to, recorded_at, recorded_by
            )
            VALUES (
                :hid, :tenant_id, :rel_id, :from_id, :to_id, :rel_type,
                :source, :valid_from, now(), now(), :actor_id
            )
            """
        ),
        {
            "hid": uuid4(),
            "tenant_id": tenant_id,
            "rel_id": relationship_id,
            "from_id": current.from_item_id,
            "to_id": current.to_item_id,
            "rel_type": current.rel_type,
            "source": current.source,
            "valid_from": current.created_at,
            "actor_id": actor_id,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="cmdb.relationship_ended",
        resource_type="cmdb.relationships",
        resource_id=str(relationship_id),
        correlation_id=correlation_id,
        summary=f"Ended {current.display_id}",
        created_by=actor_id,
    )
    updated = get_relationship(connection, tenant_id, relationship_id)
    assert updated is not None
    return updated


_INBOUND_SQL = ", ".join(f"'{name}'" for name in sorted(IMPACT_INBOUND))
_OUTBOUND_SQL = ", ".join(f"'{name}'" for name in sorted(IMPACT_OUTBOUND))


def impact_graph(
    connection: Connection,
    tenant_id: UUID,
    root_id: UUID,
    *,
    max_depth: int | None = None,
) -> dict[str, Any]:
    root = get_item(connection, tenant_id, root_id)
    if root is None:
        raise LookupError("item not found")
    depth_cap = clamp_depth(max_depth)
    nodes: dict[str, dict[str, Any]] = {
        root["id"]: {
            "id": root["id"],
            "display_id": root["display_id"],
            "name": root["name"],
            "ci_class": root["ci_class"],
            "lifecycle": root["lifecycle"],
            "depth": 0,
            "path": [root["id"]],
        }
    }
    edges: list[dict[str, str]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    frontier = [UUID(root["id"])]
    truncated = False
    depth = 0
    while frontier and depth < depth_cap:
        nxt: list[UUID] = []
        for nid in frontier:
            inbound = connection.execute(
                text(
                    f"""
                    SELECT from_item_id AS neighbor, from_item_id, to_item_id, rel_type
                    FROM cmdb.relationships
                    WHERE tenant_id = :tenant_id AND to_item_id = :nid
                      AND rel_type IN ({_INBOUND_SQL}) AND ended_at IS NULL
                    """
                ),
                {"tenant_id": tenant_id, "nid": nid},
            ).fetchall()
            outbound = connection.execute(
                text(
                    f"""
                    SELECT to_item_id AS neighbor, from_item_id, to_item_id, rel_type
                    FROM cmdb.relationships
                    WHERE tenant_id = :tenant_id AND from_item_id = :nid
                      AND rel_type IN ({_OUTBOUND_SQL}) AND ended_at IS NULL
                    """
                ),
                {"tenant_id": tenant_id, "nid": nid},
            ).fetchall()
            for row in (*inbound, *outbound):
                key = (str(row.from_item_id), str(row.to_item_id), row.rel_type)
                if key not in seen_edges:
                    seen_edges.add(key)
                    edges.append(
                        {
                            "from_id": str(row.from_item_id),
                            "to_id": str(row.to_item_id),
                            "rel_type": row.rel_type,
                        }
                    )
                nkey = str(row.neighbor)
                if nkey in nodes:
                    continue
                item = get_item(connection, tenant_id, row.neighbor)
                if item is None:
                    continue
                parent = nodes[str(nid)]
                nodes[nkey] = {
                    "id": item["id"],
                    "display_id": item["display_id"],
                    "name": item["name"],
                    "ci_class": item["ci_class"],
                    "lifecycle": item["lifecycle"],
                    "depth": depth + 1,
                    "path": [*parent["path"], item["id"]],
                }
                if depth + 1 < depth_cap:
                    nxt.append(row.neighbor)
                elif _has_further_impact(connection, tenant_id, row.neighbor):
                    truncated = True
        frontier = nxt
        depth += 1
    if frontier:
        truncated = True
    return {
        "root_id": root["id"],
        "max_depth": depth_cap,
        "truncated": truncated,
        "nodes": list(nodes.values()),
        "edges": edges,
    }


def _has_further_impact(connection: Connection, tenant_id: UUID, item_id: UUID) -> bool:
    row = connection.execute(
        text(
            f"""
            SELECT 1 FROM cmdb.relationships
            WHERE tenant_id = :tenant_id AND ended_at IS NULL
              AND (
                (to_item_id = :id AND rel_type IN ({_INBOUND_SQL}))
                OR (from_item_id = :id AND rel_type IN ({_OUTBOUND_SQL}))
              )
            LIMIT 1
            """
        ),
        {"tenant_id": tenant_id, "id": item_id},
    ).fetchone()
    return row is not None


def service_health(
    connection: Connection, tenant_id: UUID, service_id: UUID
) -> dict[str, Any]:
    item = get_item(connection, tenant_id, service_id)
    if item is None or item["ci_class"] not in SERVICE_CLASSES:
        raise LookupError("service not found")
    return {
        "id": item["id"],
        "display_id": item["display_id"],
        "name": item["name"],
        "ci_class": item["ci_class"],
        "status": "unknown",
        "basis": "cmdb",
        "detail": "Service health is unknown until event correlation (ITSM-EVT-004).",
        "max_depth": DEFAULT_MAX_DEPTH,
    }
