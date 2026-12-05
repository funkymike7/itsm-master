"""Stored impact assessments and CMDB topology snapshots. Never Execute."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.cmdb.service import get_item, impact_graph
from itsm_api.modules.cmdb.types import SERVICE_CLASSES
from itsm_api.modules.events.service import get_event
from itsm_api.modules.events.types import (
    CORRELATION_MAX_DEPTH,
    EventValidationError,
    canonical_json,
    resource_identity,
)

SCORING_PROFILE_ID = "oi-impact-v1"
SCORING_PROFILE_VERSION = 1
IMPACT_WEIGHTS: dict[str, int] = {
    "dependency": 35,
    "service_health": 30,
    "user_evidence": 20,
    "criticality": 15,
}
TOTAL_WEIGHT = 100
_DOWN = frozenset({"critical", "major"})


class ImpactValidationError(EventValidationError):
    """Impact assessment input is not valid."""

    def __init__(self, message: str, *, code: str = "invalid_impact") -> None:
        super().__init__(message)
        self.code = code


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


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


def _combine(factor_scores: dict[str, float | None]) -> dict[str, float]:
    available = 0.0
    weighted = 0.0
    for name, weight in IMPACT_WEIGHTS.items():
        raw = factor_scores.get(name)
        if raw is None:
            continue
        available += weight
        weighted += weight * (max(0.0, min(100.0, float(raw))) / 100.0)
    if available <= 0:
        return {"score": 0.0, "coverage": 0.0}
    return {
        "score": round(100.0 * weighted / available, 2),
        "coverage": round(100.0 * available / TOTAL_WEIGHT, 2),
    }


def _item_by_external(
    connection: Connection, tenant_id: UUID, external_id: str
) -> dict[str, Any] | None:
    if not external_id:
        return None
    row = connection.execute(
        text(
            """
            SELECT id FROM cmdb.items
            WHERE tenant_id = :tenant_id AND external_id = :external_id
            ORDER BY created_at ASC LIMIT 1
            """
        ),
        {"tenant_id": tenant_id, "external_id": external_id},
    ).fetchone()
    if row is None:
        return None
    return get_item(connection, tenant_id, row.id)


def _authorized_count(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    if number < 0:
        return None
    return number


def _open_event_identities(
    connection: Connection, tenant_id: UUID
) -> dict[str, str]:
    rows = connection.execute(
        text(
            """
            SELECT severity, resource FROM events.normalized
            WHERE tenant_id = :tenant_id AND status = 'open' AND suppressed = false
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchall()
    matched: dict[str, str] = {}
    for row in rows:
        resource = row.resource if isinstance(row.resource, dict) else {}
        if isinstance(row.resource, str):
            try:
                loaded = json.loads(row.resource)
            except json.JSONDecodeError:
                loaded = {}
            resource = loaded if isinstance(loaded, dict) else {}
        ident = resource_identity(resource)
        if ident:
            matched[ident] = str(row.severity)
    return matched


def _node_from_item(item: dict[str, Any], *, depth: int | None = None) -> dict[str, Any]:
    return {
        "id": item["id"],
        "display_id": item["display_id"],
        "name": item["name"],
        "ci_class": item["ci_class"],
        "external_id": item.get("external_id"),
        "lifecycle": item.get("lifecycle"),
        "attributes": item.get("attributes") or {},
        "depth": depth,
    }


def _expand_redundancy_peers(
    connection: Connection, tenant_id: UUID, nodes: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Include redundant CIs that share a group with a snapshot member."""
    seen = {str(node["id"]) for node in nodes}
    extras: list[dict[str, Any]] = []
    groups = {
        str((node.get("attributes") or {}).get("redundancy_group") or "").strip()
        for node in nodes
    }
    groups.discard("")
    for group in groups:
        rows = connection.execute(
            text(
                """
                SELECT id FROM cmdb.items
                WHERE tenant_id = :tenant_id
                  AND attributes ->> 'redundancy_group' = :group
                """
            ),
            {"tenant_id": tenant_id, "group": group},
        ).fetchall()
        for row in rows:
            if str(row.id) in seen:
                continue
            item = get_item(connection, tenant_id, row.id)
            if item is None:
                continue
            extras.append(_node_from_item(item))
            seen.add(str(row.id))
    return [*nodes, *extras]


def capture_topology_snapshot(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    event_id: UUID,
    root_ci_id: UUID,
    graph: dict[str, Any],
) -> dict[str, Any]:
    nodes = []
    for node in graph.get("nodes") or []:
        item = get_item(connection, tenant_id, UUID(str(node["id"])))
        if item is None:
            continue
        nodes.append(_node_from_item(item, depth=node.get("depth")))
    nodes = _expand_redundancy_peers(connection, tenant_id, nodes)
    payload = {
        "root_id": graph.get("root_id"),
        "max_depth": graph.get("max_depth"),
        "truncated": graph.get("truncated"),
        "nodes": nodes,
        "edges": graph.get("edges") or [],
    }
    digest = hashlib.sha256(canonical_json(payload).encode()).hexdigest()
    existing = connection.execute(
        text(
            """
            SELECT id, tenant_id, display_id, event_id, root_ci_id, digest, snapshot,
                   captured_at, created_at
            FROM intelligence.topology_snapshots
            WHERE tenant_id = :tenant_id AND event_id = :event_id AND digest = :digest
            ORDER BY captured_at DESC
            LIMIT 1
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id, "digest": digest},
    ).fetchone()
    if existing is not None:
        return {
            "id": str(existing.id),
            "display_id": existing.display_id,
            "digest": existing.digest,
            "snapshot": existing.snapshot if isinstance(existing.snapshot, dict) else payload,
            "captured_at": _iso(existing.captured_at),
        }
    actor_id = _actor_id(connection, actor)
    snapshot_id = uuid4()
    display_id = _next_display(
        connection, tenant_id, "intelligence.topology_snapshot_counters", "TOPO"
    )
    connection.execute(
        text(
            """
            INSERT INTO intelligence.topology_snapshots (
                id, tenant_id, display_id, event_id, root_ci_id, digest, snapshot,
                captured_at, created_at, created_by
            )
            VALUES (
                :id, :tenant_id, :display_id, :event_id, :root_ci_id, :digest,
                CAST(:snapshot AS jsonb), now(), now(), :created_by
            )
            """
        ),
        {
            "id": snapshot_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "event_id": event_id,
            "root_ci_id": root_ci_id,
            "digest": digest,
            "snapshot": json.dumps(payload),
            "created_by": actor_id,
        },
    )
    return {
        "id": str(snapshot_id),
        "display_id": display_id,
        "digest": digest,
        "snapshot": payload,
        "captured_at": None,
    }


def _redundancy_groups(nodes: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        attributes = node.get("attributes") if isinstance(node.get("attributes"), dict) else {}
        group = str(attributes.get("redundancy_group") or "").strip()
        if not group:
            continue
        groups.setdefault(group, []).append(node)
    return {key: value for key, value in groups.items() if len(value) > 1}


def _payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "event_id": str(row.event_id),
        "outage": bool(row.outage),
        "redundancy_applied": bool(row.redundancy_applied),
        "observed_versus_inferred": row.observed_versus_inferred,
        "affected_user_count": (
            int(row.affected_user_count) if row.affected_user_count is not None else None
        ),
        "affected_customer_count": (
            int(row.affected_customer_count)
            if row.affected_customer_count is not None
            else None
        ),
        "affected_service_count": (
            int(row.affected_service_count) if row.affected_service_count is not None else None
        ),
        "availability_impact": row.availability_impact,
        "performance_impact": row.performance_impact,
        "sla_impact": row.sla_impact,
        "business_impact_summary": row.business_impact_summary,
        "impact_confidence": (
            float(row.impact_confidence) if row.impact_confidence is not None else None
        ),
        "factor_scores": row.factor_scores if isinstance(row.factor_scores, dict) else {},
        "score": float(row.score) if row.score is not None else None,
        "coverage": float(row.coverage) if row.coverage is not None else None,
        "health_status": row.health_status,
        "criticality": row.criticality,
        "failed_ci_ids": row.failed_ci_ids if isinstance(row.failed_ci_ids, list) else [],
        "healthy_redundant_peers": (
            row.healthy_redundant_peers
            if isinstance(row.healthy_redundant_peers, list)
            else []
        ),
        "affected_services": (
            row.affected_services if isinstance(row.affected_services, list) else []
        ),
        "scoring_profile_id": row.scoring_profile_id,
        "scoring_profile_version": int(row.scoring_profile_version),
        "topology_snapshot_id": (
            str(row.topology_snapshot_id) if row.topology_snapshot_id else None
        ),
        "creation_method": row.creation_method,
        "created_at": _iso(row.created_at),
    }


def get_impact_assessment(
    connection: Connection, tenant_id: UUID, assessment_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, tenant_id, event_id, display_id, outage, redundancy_applied,
                   observed_versus_inferred, affected_user_count, affected_customer_count,
                   affected_service_count, availability_impact, performance_impact,
                   sla_impact, business_impact_summary, impact_confidence, factor_scores,
                   score, coverage, health_status, criticality, failed_ci_ids,
                   healthy_redundant_peers, affected_services, scoring_profile_id,
                   scoring_profile_version, topology_snapshot_id, creation_method,
                   created_at
            FROM intelligence.impact_assessments
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": assessment_id},
    ).fetchone()
    return _payload(row) if row else None


def latest_impact_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, tenant_id, event_id, display_id, outage, redundancy_applied,
                   observed_versus_inferred, affected_user_count, affected_customer_count,
                   affected_service_count, availability_impact, performance_impact,
                   sla_impact, business_impact_summary, impact_confidence, factor_scores,
                   score, coverage, health_status, criticality, failed_ci_ids,
                   healthy_redundant_peers, affected_services, scoring_profile_id,
                   scoring_profile_version, topology_snapshot_id, creation_method,
                   created_at
            FROM intelligence.impact_assessments
            WHERE tenant_id = :tenant_id AND event_id = :event_id
            ORDER BY created_at DESC, display_id DESC
            LIMIT 1
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).fetchone()
    return _payload(row) if row else None


def assess_impact(
    connection: Connection,
    *,
    tenant_id: UUID,
    event_id: UUID,
    actor: str,
    creation_method: str = "SYSTEM",
) -> dict[str, Any]:
    """Score service impact from a topology snapshot. Unknown counts stay null."""
    event = get_event(connection, tenant_id, event_id)
    if event is None:
        raise ImpactValidationError("Event not found in this tenant", code="event_not_found")
    identity = resource_identity(event.get("resource"))
    item = _item_by_external(connection, tenant_id, identity)
    snapshot_row: dict[str, Any] | None = None
    nodes: list[dict[str, Any]] = []
    if item is not None:
        graph = impact_graph(
            connection, tenant_id, UUID(item["id"]), max_depth=CORRELATION_MAX_DEPTH
        )
        snapshot_row = capture_topology_snapshot(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            event_id=event_id,
            root_ci_id=UUID(item["id"]),
            graph=graph,
        )
        snapshot = snapshot_row.get("snapshot") or {}
        nodes = snapshot.get("nodes") or []

    open_by_ident = _open_event_identities(connection, tenant_id)
    failed: list[dict[str, Any]] = []
    for node in nodes:
        external = str(node.get("external_id") or "")
        if external and external in open_by_ident:
            failed.append(node)
    failed_ids = [str(node["id"]) for node in failed]
    groups = _redundancy_groups(nodes)
    healthy_peers: list[dict[str, Any]] = []
    redundancy_applied = False
    outage_from_groups = False
    covered_failed: set[str] = set()
    for group_name, members in groups.items():
        failed_in_group = [node for node in members if str(node["id"]) in failed_ids]
        healthy = [node for node in members if str(node["id"]) not in failed_ids]
        if failed_in_group and healthy:
            redundancy_applied = True
            covered_failed.update(str(node["id"]) for node in failed_in_group)
            for peer in healthy:
                healthy_peers.append(
                    {
                        "id": peer["id"],
                        "display_id": peer.get("display_id"),
                        "name": peer.get("name"),
                        "redundancy_group": group_name,
                    }
                )
        elif failed_in_group and not healthy:
            outage_from_groups = True
    uncovered_failed = [node_id for node_id in failed_ids if node_id not in covered_failed]
    outage = bool(uncovered_failed) or outage_from_groups

    services = [node for node in nodes if node.get("ci_class") in SERVICE_CLASSES]
    if outage:
        health_status = "down"
        availability_impact = "outage"
    elif failed:
        health_status = "degraded"
        availability_impact = "degraded"
    elif nodes:
        health_status = "ok"
        availability_impact = "none"
    else:
        health_status = "unknown"
        availability_impact = "unknown"

    labels = event.get("labels") if isinstance(event.get("labels"), dict) else {}
    extensions = event.get("extensions") if isinstance(event.get("extensions"), dict) else {}
    user_count = _authorized_count(
        labels.get("affected_user_count") or extensions.get("affected_user_count")
    )
    customer_count = _authorized_count(
        labels.get("affected_customer_count") or extensions.get("affected_customer_count")
    )
    observed = bool(item and identity and identity == item.get("external_id"))
    criticality = None
    if item:
        attributes = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
        criticality = attributes.get("criticality") or (
            "high" if item.get("ci_class") in SERVICE_CLASSES else "medium"
        )

    factor_scores: dict[str, float | None] = {
        "dependency": 100.0 if nodes else None,
        "service_health": 100.0 if health_status != "unknown" else None,
        "user_evidence": 100.0 if user_count is not None else None,
        "criticality": 80.0 if criticality else None,
    }
    combined = _combine(factor_scores)
    summary_parts = []
    if redundancy_applied and not outage:
        summary_parts.append(
            "A redundant peer remains healthy, so this is not scored as a service outage."
        )
    elif outage:
        summary_parts.append(
            "Impact walks a topology snapshot and treats uncovered failure as down."
        )
    else:
        summary_parts.append("No uncovered failed dependency on the snapshot.")
    if user_count is None:
        summary_parts.append("Affected user count is unknown.")
    summary = " ".join(summary_parts)

    actor_id = _actor_id(connection, actor)
    assessment_id = uuid4()
    display_id = _next_display(
        connection, tenant_id, "intelligence.impact_counters", "IMP"
    )
    connection.execute(
        text(
            """
            INSERT INTO intelligence.impact_assessments (
                id, tenant_id, event_id, display_id, outage, redundancy_applied,
                observed_versus_inferred, affected_user_count, affected_customer_count,
                affected_service_count, availability_impact, performance_impact,
                sla_impact, business_impact_summary, impact_confidence, factor_scores,
                score, coverage, health_status, criticality, failed_ci_ids,
                healthy_redundant_peers, affected_services, scoring_profile_id,
                scoring_profile_version, topology_snapshot_id, creation_method,
                created_at, created_by
            )
            VALUES (
                :id, :tenant_id, :event_id, :display_id, :outage, :redundancy_applied,
                :ovi, :users, :customers, :services, :availability, :performance,
                :sla, :summary, :confidence, CAST(:factors AS jsonb),
                :score, :coverage, :health, :criticality, CAST(:failed AS jsonb),
                CAST(:peers AS jsonb), CAST(:affected AS jsonb), :profile_id,
                :profile_version, :snapshot_id, :creation_method, now(), :created_by
            )
            """
        ),
        {
            "id": assessment_id,
            "tenant_id": tenant_id,
            "event_id": event_id,
            "display_id": display_id,
            "outage": outage,
            "redundancy_applied": redundancy_applied,
            "ovi": "observed" if observed else "inferred",
            "users": user_count,
            "customers": customer_count,
            "services": len(services) if services else None,
            "availability": availability_impact,
            "performance": "unknown",
            "sla": "unknown",
            "summary": summary,
            "confidence": combined["score"],
            "factors": json.dumps(factor_scores),
            "score": combined["score"],
            "coverage": combined["coverage"],
            "health": health_status,
            "criticality": criticality,
            "failed": json.dumps(failed_ids),
            "peers": json.dumps(healthy_peers),
            "affected": json.dumps(
                [
                    {
                        "id": node["id"],
                        "display_id": node.get("display_id"),
                        "name": node.get("name"),
                        "ci_class": node.get("ci_class"),
                    }
                    for node in services
                ]
            ),
            "profile_id": SCORING_PROFILE_ID,
            "profile_version": SCORING_PROFILE_VERSION,
            "snapshot_id": UUID(snapshot_row["id"]) if snapshot_row else None,
            "creation_method": creation_method,
            "created_by": actor_id,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.impact.created",
        resource_type="impact_assessment",
        resource_id=str(assessment_id),
        summary=f"{display_id} {health_status}",
        created_by=actor_id,
    )
    payload = get_impact_assessment(connection, tenant_id, assessment_id)
    assert payload is not None
    return payload


def impact_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any]:
    latest = latest_impact_for_event(connection, tenant_id, event_id)
    return {
        "latest": latest,
        "unknown_counts_are_null": True,
        "redundancy_does_not_imply_outage": True,
    }
