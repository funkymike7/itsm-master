"""Stored root-cause assessments. Identification scores are not consulted."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.cmdb.service import get_item, impact_graph
from itsm_api.modules.events.graph import graph_for_event
from itsm_api.modules.events.service import get_event
from itsm_api.modules.events.types import CORRELATION_MAX_DEPTH, EventValidationError
from itsm_api.modules.intelligence.impact import capture_topology_snapshot

SCORING_PROFILE_ID = "oi-rca-v1"
SCORING_PROFILE_VERSION = 1
RCA_WEIGHTS: dict[str, int] = {
    "diagnostic": 35,
    "topology": 20,
    "temporal": 15,
    "causal_pattern": 15,
    "counterevidence": 15,
}
TOTAL_WEIGHT = 100
MIN_COVERAGE = 60.0
CANDIDATE_MIN = 75.0
ALTERNATIVE_MARGIN = 15.0
CAUSAL_TYPES = frozenset(
    {"CAUSES", "POTENTIALLY_CAUSES", "ROOT_CAUSE_OF", "CONTRIBUTES_TO", "PARENT_OF"}
)
LAYER_SCORE = {
    "host": 100.0,
    "database": 95.0,
    "network": 90.0,
    "cluster": 80.0,
    "workload": 70.0,
    "namespace": 65.0,
    "application_service": 50.0,
    "software": 25.0,
    "business_service": 20.0,
    "cloud_resource": 60.0,
    "linux_virtual_machine": 100.0,
    "windows_virtual_machine": 100.0,
    "aws_virtual_machine": 100.0,
    "azure_virtual_machine": 100.0,
    "linux_container": 70.0,
    "windows_container": 70.0,
    "aws_container": 70.0,
    "azure_container": 70.0,
}


class RcaValidationError(EventValidationError):
    """Root-cause assessment input is not valid."""

    def __init__(self, message: str, *, code: str = "invalid_rca") -> None:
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


def _next_display(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO intelligence.rca_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = intelligence.rca_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"RCA-{int(row.last_value):07d}"


def _as_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    text_value = str(value).strip()
    if text_value.endswith("Z"):
        text_value = text_value[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text_value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _resource_identity(resource: Any) -> str:
    if not isinstance(resource, dict):
        return ""
    return str(
        resource.get("identity")
        or resource.get("ci_id")
        or resource.get("host")
        or resource.get("name")
        or ""
    ).strip()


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


def _combine(factor_scores: dict[str, float | None]) -> dict[str, float]:
    available = 0.0
    weighted = 0.0
    for name, weight in RCA_WEIGHTS.items():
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


def _diagnostic_score(event: dict[str, Any]) -> float | None:
    extensions = event.get("extensions") if isinstance(event.get("extensions"), dict) else {}
    metrics = event.get("metrics") if isinstance(event.get("metrics"), dict) else {}
    labels = event.get("labels") if isinstance(event.get("labels"), dict) else {}
    code = str(extensions.get("error_code") or labels.get("error_code") or "").strip()
    metric_value = metrics.get("value")
    if metric_value is None:
        metric_value = extensions.get("metric_value")
    if code and metric_value is not None:
        return 100.0
    if code:
        return 85.0
    if metric_value is not None:
        return 70.0
    summary = str(event.get("summary") or "").strip()
    if summary:
        return 40.0
    return None


def _topology_score(item: dict[str, Any] | None) -> float | None:
    if item is None:
        return None
    return LAYER_SCORE.get(str(item.get("ci_class") or ""), 40.0)


def _temporal_score(
    candidate: dict[str, Any], focus: dict[str, Any], edges: list[dict[str, Any]]
) -> float | None:
    cand_time = _as_utc(candidate.get("observed_at"))
    focus_time = _as_utc(focus.get("observed_at"))
    precedes = any(
        edge.get("relationship_type") == "PRECEDES"
        and edge.get("source_event_id") == candidate["id"]
        and edge.get("target_event_id") == focus["id"]
        for edge in edges
    )
    if precedes:
        return 100.0
    if cand_time is None or focus_time is None:
        return None
    if cand_time < focus_time:
        return 100.0
    if cand_time == focus_time:
        return 50.0
    return 10.0


def _causal_score(
    candidate_id: str, focus_id: str, edges: list[dict[str, Any]]
) -> float | None:
    outgoing = [
        edge
        for edge in edges
        if edge.get("source_event_id") == candidate_id
        and edge.get("relationship_type") in CAUSAL_TYPES
    ]
    if not outgoing:
        if candidate_id == focus_id:
            incoming = [
                edge
                for edge in edges
                if edge.get("target_event_id") == focus_id
                and edge.get("relationship_type") in CAUSAL_TYPES
            ]
            return 15.0 if incoming else 25.0
        return 0.0
    types = {edge.get("relationship_type") for edge in outgoing}
    if "ROOT_CAUSE_OF" in types or "CAUSES" in types:
        if any(edge.get("target_event_id") == focus_id for edge in outgoing):
            return 100.0
        return 85.0
    if "PARENT_OF" in types:
        return 70.0
    if "CONTRIBUTES_TO" in types:
        return 55.0
    if "POTENTIALLY_CAUSES" in types:
        return 45.0
    return 20.0


def _role_for(candidate_id: str, edges: list[dict[str, Any]], *, is_top: bool) -> str:
    outgoing = [
        edge
        for edge in edges
        if edge.get("source_event_id") == candidate_id
        and edge.get("relationship_type") in CAUSAL_TYPES
    ]
    incoming = [
        edge
        for edge in edges
        if edge.get("target_event_id") == candidate_id
        and edge.get("relationship_type") in CAUSAL_TYPES
    ]
    types_out = {edge.get("relationship_type") for edge in outgoing}
    if "CONTRIBUTES_TO" in types_out and not is_top:
        return "contributing"
    if incoming and not outgoing:
        return "symptom"
    if is_top:
        return "underlying"
    if outgoing:
        return "trigger"
    return "symptom"


def _payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "event_id": str(row.event_id),
        "status": row.status,
        "confirmed": bool(row.confirmed),
        "confirmation_owner": "problem",
        "selected_event_id": str(row.selected_event_id) if row.selected_event_id else None,
        "alternative_root_ids": (
            row.alternative_root_ids if isinstance(row.alternative_root_ids, list) else []
        ),
        "candidates": row.candidates if isinstance(row.candidates, list) else [],
        "factor_scores": row.factor_scores if isinstance(row.factor_scores, dict) else {},
        "score": float(row.score) if row.score is not None else None,
        "coverage": float(row.coverage) if row.coverage is not None else None,
        "missing_diagnostics": (
            row.missing_diagnostics if isinstance(row.missing_diagnostics, list) else []
        ),
        "contradictions": row.contradictions if isinstance(row.contradictions, list) else [],
        "explanation": row.explanation,
        "scoring_profile_id": row.scoring_profile_id,
        "scoring_profile_version": int(row.scoring_profile_version),
        "topology_snapshot_id": (
            str(row.topology_snapshot_id) if row.topology_snapshot_id else None
        ),
        "creation_method": row.creation_method,
        "created_at": _iso(row.created_at),
    }


def get_rca_assessment(
    connection: Connection, tenant_id: UUID, assessment_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, tenant_id, event_id, display_id, status, confirmed,
                   selected_event_id, alternative_root_ids, candidates, factor_scores,
                   score, coverage, missing_diagnostics, contradictions, explanation,
                   scoring_profile_id, scoring_profile_version, topology_snapshot_id,
                   creation_method, created_at
            FROM intelligence.root_cause_assessments
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": assessment_id},
    ).fetchone()
    return _payload(row) if row else None


def latest_rca_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, tenant_id, event_id, display_id, status, confirmed,
                   selected_event_id, alternative_root_ids, candidates, factor_scores,
                   score, coverage, missing_diagnostics, contradictions, explanation,
                   scoring_profile_id, scoring_profile_version, topology_snapshot_id,
                   creation_method, created_at
            FROM intelligence.root_cause_assessments
            WHERE tenant_id = :tenant_id AND event_id = :event_id
            ORDER BY created_at DESC, display_id DESC
            LIMIT 1
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).fetchone()
    return _payload(row) if row else None


def assess_root_cause(
    connection: Connection,
    *,
    tenant_id: UUID,
    event_id: UUID,
    actor: str,
    creation_method: str = "SYSTEM",
) -> dict[str, Any]:
    """Rank root candidates from the event graph. Does not read identification."""
    focus = get_event(connection, tenant_id, event_id)
    if focus is None:
        raise RcaValidationError("Event not found in this tenant", code="event_not_found")
    graph = graph_for_event(connection, tenant_id, event_id)
    neighborhood = graph.get("neighborhood") or {}
    nodes = neighborhood.get("nodes") or []
    edges = neighborhood.get("edges") or []
    node_ids = [UUID(str(node["id"])) for node in nodes]
    events_by_id: dict[str, dict[str, Any]] = {}
    for node_id in node_ids:
        loaded = get_event(connection, tenant_id, node_id)
        if loaded is not None:
            events_by_id[loaded["id"]] = loaded
    if focus["id"] not in events_by_id:
        events_by_id[focus["id"]] = focus

    incoming_causal = {
        edge["target_event_id"]
        for edge in edges
        if edge.get("relationship_type") in CAUSAL_TYPES
    }
    candidate_ids = [
        node_id
        for node_id in events_by_id
        if node_id not in incoming_causal or node_id == focus["id"]
    ]
    if not candidate_ids:
        candidate_ids = [focus["id"]]

    ranked: list[dict[str, Any]] = []
    for cand_id in candidate_ids:
        event = events_by_id[cand_id]
        identity = _resource_identity(event.get("resource"))
        item = _item_by_external(connection, tenant_id, identity)
        factors: dict[str, float | None] = {
            "diagnostic": _diagnostic_score(event),
            "topology": _topology_score(item),
            "temporal": _temporal_score(event, focus, edges),
            "causal_pattern": _causal_score(cand_id, focus["id"], edges),
            "counterevidence": 100.0,
        }
        combined = _combine(factors)
        evidence_for: list[str] = []
        evidence_against: list[str] = []
        if factors["diagnostic"] and factors["diagnostic"] >= 70:
            evidence_for.append("direct diagnostic evidence on the candidate")
        else:
            evidence_against.append("limited diagnostic evidence")
        if factors["causal_pattern"] and factors["causal_pattern"] >= 70:
            evidence_for.append("causal or hierarchy edge toward the focus event")
        if factors["temporal"] == 10.0:
            evidence_against.append("candidate observed after the focus event")
        if item:
            evidence_for.append(f"CMDB class {item.get('ci_class')}")
        ranked.append(
            {
                "event_id": cand_id,
                "display_id": event.get("display_id"),
                "summary": event.get("summary"),
                "status": event.get("status"),
                "ci_class": item.get("ci_class") if item else None,
                "factor_scores": factors,
                "score": combined["score"],
                "coverage": combined["coverage"],
                "evidence_for": evidence_for,
                "evidence_against": evidence_against,
            }
        )
    ranked.sort(key=lambda row: (-float(row["score"]), row["display_id"] or ""))
    if len(ranked) > 1:
        for row in ranked:
            others = [peer for peer in ranked if peer["event_id"] != row["event_id"]]
            close = [
                peer
                for peer in others
                if abs(float(peer["score"]) - float(row["score"])) <= ALTERNATIVE_MARGIN
            ]
            if close:
                row["factor_scores"]["counterevidence"] = 55.0
                row["evidence_against"].append("alternative root candidates remain")
                combined = _combine(row["factor_scores"])
                row["score"] = combined["score"]
                row["coverage"] = combined["coverage"]
        ranked.sort(key=lambda row: (-float(row["score"]), row["display_id"] or ""))

    top = ranked[0] if ranked else None
    alternatives = []
    if top is not None:
        alternatives = [
            row["event_id"]
            for row in ranked
            if row["event_id"] != top["event_id"] and row["event_id"] != focus["id"]
        ]
    for index, row in enumerate(ranked):
        row["role"] = _role_for(row["event_id"], edges, is_top=index == 0)
        row["is_alternative"] = row["event_id"] in alternatives
        if row["event_id"] == focus["id"] and index == 0 and alternatives:
            row["role"] = "symptom"

    status = "HYPOTHESIS"
    if (
        top is not None
        and float(top["score"]) >= CANDIDATE_MIN
        and float(top["coverage"]) >= MIN_COVERAGE
    ):
        status = "CANDIDATE"

    missing: list[str] = []
    contradictions: list[str] = []
    if top is not None:
        if top["factor_scores"].get("diagnostic") in (None, 40.0):
            missing.append("independent diagnostic on the leading candidate")
        if alternatives:
            contradictions.append("more than one plausible root remains")
        if top["event_id"] == focus["id"] and any(
            edge.get("relationship_type") in CAUSAL_TYPES for edge in edges
        ):
            contradictions.append("focus event is not a source in the causal chain")

    snapshot = None
    identity = _resource_identity(focus.get("resource"))
    item = _item_by_external(connection, tenant_id, identity)
    if item is not None:
        graph_payload = impact_graph(
            connection, tenant_id, UUID(item["id"]), max_depth=CORRELATION_MAX_DEPTH
        )
        snapshot = capture_topology_snapshot(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            event_id=event_id,
            root_ci_id=UUID(item["id"]),
            graph=graph_payload,
        )

    explanation_parts = []
    if top is not None:
        explanation_parts.append(
            f"{top['display_id']} is the leading candidate ({top['role']}, score {top['score']})."
        )
        if alternatives:
            explanation_parts.append("Alternative roots stay visible and are not discarded.")
        explanation_parts.append("Problem Management owns confirmed root cause.")
    else:
        explanation_parts.append("No root candidates were ranked.")
    explanation = " ".join(explanation_parts)

    actor_id = _actor_id(connection, actor)
    assessment_id = uuid4()
    display_id = _next_display(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO intelligence.root_cause_assessments (
                id, tenant_id, event_id, display_id, status, confirmed,
                selected_event_id, alternative_root_ids, candidates, factor_scores,
                score, coverage, missing_diagnostics, contradictions, explanation,
                scoring_profile_id, scoring_profile_version, topology_snapshot_id,
                creation_method, created_at, created_by
            )
            VALUES (
                :id, :tenant_id, :event_id, :display_id, :status, false,
                :selected_event_id, CAST(:alternative_root_ids AS jsonb),
                CAST(:candidates AS jsonb), CAST(:factor_scores AS jsonb),
                :score, :coverage, CAST(:missing AS jsonb), CAST(:contradictions AS jsonb),
                :explanation, :profile_id, :profile_version, :snapshot_id,
                :creation_method, now(), :created_by
            )
            """
        ),
        {
            "id": assessment_id,
            "tenant_id": tenant_id,
            "event_id": event_id,
            "display_id": display_id,
            "status": status,
            "selected_event_id": UUID(top["event_id"]) if top else None,
            "alternative_root_ids": json.dumps(alternatives),
            "candidates": json.dumps(ranked),
            "factor_scores": json.dumps(top["factor_scores"] if top else {}),
            "score": top["score"] if top else None,
            "coverage": top["coverage"] if top else None,
            "missing": json.dumps(missing),
            "contradictions": json.dumps(contradictions),
            "explanation": explanation,
            "profile_id": SCORING_PROFILE_ID,
            "profile_version": SCORING_PROFILE_VERSION,
            "snapshot_id": UUID(snapshot["id"]) if snapshot else None,
            "creation_method": creation_method,
            "created_by": actor_id,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.rca.created",
        resource_type="root_cause_assessment",
        resource_id=str(assessment_id),
        summary=f"{display_id} {status}",
        created_by=actor_id,
    )
    payload = get_rca_assessment(connection, tenant_id, assessment_id)
    assert payload is not None
    return payload


def rca_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any]:
    latest = latest_rca_for_event(connection, tenant_id, event_id)
    return {
        "latest": latest,
        "identification_is_authority": False,
        "confirmation_owner": "problem",
    }
