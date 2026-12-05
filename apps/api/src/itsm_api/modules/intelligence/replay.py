"""Historical shadow replay and calibration. Never writes production weights."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.modules.audit.service import record_event
from itsm_api.modules.events.service import get_event
from itsm_api.modules.intelligence.common import (
    IntelligenceValidationError,
    actor_id,
    dump_row,
    iso,
    next_display,
    utcnow,
)
from itsm_api.modules.intelligence.identify import retrieve_candidates, score_candidate
from itsm_api.modules.intelligence.scoring import (
    SCORING_PROFILE_ID,
    SCORING_PROFILE_VERSION,
    decide,
)
from itsm_api.tenancy import set_tenant_guc

POSITIVE = {"TRUE_POSITIVE"}
NEGATIVE = {"FALSE_POSITIVE", "TRUE_NEGATIVE"}


def _margin(ranked: list[dict[str, Any]]) -> float:
    if not ranked:
        return 0.0
    if len(ranked) == 1:
        return 100.0
    return round(
        float(ranked[0]["identification_score"]) - float(ranked[1]["identification_score"]),
        2,
    )


def shadow_score_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any]:
    """Score without inserting an assessment. Shadow / lab only."""
    event = get_event(connection, tenant_id, event_id)
    if event is None:
        return {"event_id": str(event_id), "decision": "FAILED", "score": None}
    retrieved = retrieve_candidates(connection, tenant_id, event)
    llm = {"status": "abstained", "scores": {}}
    ranked: list[dict[str, Any]] = []
    for candidate in retrieved:
        scored = score_candidate(event, candidate, llm)
        if scored is not None:
            ranked.append(scored)
    ranked.sort(
        key=lambda row: (
            float(row["identification_score"]),
            float(row["evidence_coverage"]),
        ),
        reverse=True,
    )
    margin = _margin(ranked)
    top = ranked[0] if ranked else None
    if top is None:
        decision = "UNKNOWN"
        score = None
        coverage = 0.0
    else:
        decision = decide(
            score=float(top["identification_score"]),
            coverage=float(top["evidence_coverage"]),
            margin=margin,
            discriminating=bool(top["discriminating"]),
            candidate_count=len(ranked),
        )
        score = float(top["identification_score"])
        coverage = float(top["evidence_coverage"])
    probability = None if score is None else max(0.0, min(1.0, score / 100.0))
    return {
        "event_id": str(event_id),
        "decision": decision,
        "score": score,
        "coverage": coverage,
        "probability": probability,
    }


def _brier(pairs: list[tuple[float, int]]) -> float | None:
    if not pairs:
        return None
    total = sum((prob - outcome) ** 2 for prob, outcome in pairs)
    return round(total / len(pairs), 6)


def _reliability_bins(pairs: list[tuple[float, int]]) -> list[dict[str, Any]]:
    bins: list[dict[str, Any]] = []
    for index in range(10):
        low = index / 10
        high = (index + 1) / 10
        members = [pair for pair in pairs if low <= pair[0] < high or (index == 9 and pair[0] == 1)]
        if not members:
            continue
        avg_p = sum(item[0] for item in members) / len(members)
        avg_y = sum(item[1] for item in members) / len(members)
        bins.append(
            {
                "bin": index,
                "low": low,
                "high": high,
                "count": len(members),
                "mean_probability": round(avg_p, 4),
                "mean_outcome": round(avg_y, 4),
            }
        )
    return bins


def run_replay(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any] | None = None,
    schedule_id: UUID | None = None,
    run_id: UUID | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    payload = dict(body or {})
    if payload.get("mode") not in (None, "SHADOW"):
        raise IntelligenceValidationError("replay mode must be SHADOW")
    actor_uuid = actor_id(connection, actor)
    stamp = utcnow(now)
    labels = list(
        connection.execute(
            text(
                """
                SELECT id, event_id, label, created_at
                FROM intelligence.feedback_labels
                WHERE tenant_id = :tenant_id
                ORDER BY created_at ASC
                """
            ),
            {"tenant_id": tenant_id},
        ).mappings()
    )
    midpoint = max(1, len(labels) // 2) if labels else 0
    holdout = labels[midpoint:]
    tp = fp = fn = tn = abstain = 0
    pairs: list[tuple[float, int]] = []
    for row in holdout:
        scored = shadow_score_event(connection, tenant_id, row.event_id)
        identified = scored["decision"] == "IDENTIFIED"
        if scored["decision"] in {"UNKNOWN", "FAILED"}:
            abstain += 1
        if row.label in POSITIVE:
            if identified:
                tp += 1
            else:
                fn += 1
            if scored["probability"] is not None:
                pairs.append((float(scored["probability"]), 1))
        elif row.label in NEGATIVE:
            if identified:
                fp += 1
            else:
                tn += 1
            if scored["probability"] is not None:
                pairs.append((float(scored["probability"]), 0))
        elif row.label in {"ABSTAIN_OK", "UNKNOWN_OK"} and scored["decision"] != "IDENTIFIED":
            tn += 1
    sample = tp + fp + fn + tn
    precision = round(tp / (tp + fp), 4) if (tp + fp) else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) else None
    fpr = round(fp / (fp + tn), 4) if (fp + tn) else None
    coverage = round((sample - abstain) / sample, 4) if sample else 0.0
    metrics = {
        "precision": precision,
        "recall": recall,
        "false_positive_rate": fpr,
        "abstention": abstain,
        "coverage": coverage,
        "sample_size": sample,
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "production_weights_changed": False,
    }
    replay_id = uuid4()
    display_id = next_display(connection, tenant_id, "replay")
    connection.execute(
        text(
            """
            INSERT INTO intelligence.replay_runs (
                id, tenant_id, display_id, schedule_id, run_id,
                scoring_profile_id, scoring_profile_version, mode, status,
                scope, metrics, created_at, created_by, finished_at
            ) VALUES (
                :id, :tenant_id, :display_id, :schedule_id, :run_id,
                :profile_id, :profile_version, 'SHADOW', 'SUCCEEDED',
                CAST(:scope AS jsonb), CAST(:metrics AS jsonb),
                :created_at, :created_by, :finished_at
            )
            """
        ),
        {
            "id": replay_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "schedule_id": schedule_id,
            "run_id": run_id,
            "profile_id": SCORING_PROFILE_ID,
            "profile_version": SCORING_PROFILE_VERSION,
            "scope": json.dumps({"split": "time", "holdout_after_index": midpoint}),
            "metrics": json.dumps(metrics),
            "created_at": stamp,
            "created_by": actor_uuid,
            "finished_at": stamp,
        },
    )
    calibration_id = uuid4()
    cal_display = next_display(connection, tenant_id, "calibration")
    connection.execute(
        text(
            """
            INSERT INTO intelligence.calibration_reports (
                id, tenant_id, display_id, replay_id, bins, brier_score,
                sample_size, holdout_split, production_weights_changed,
                created_at, created_by
            ) VALUES (
                :id, :tenant_id, :display_id, :replay_id, CAST(:bins AS jsonb),
                :brier, :sample_size, CAST(:split AS jsonb), false,
                :created_at, :created_by
            )
            """
        ),
        {
            "id": calibration_id,
            "tenant_id": tenant_id,
            "display_id": cal_display,
            "replay_id": replay_id,
            "bins": json.dumps(_reliability_bins(pairs)),
            "brier": _brier(pairs),
            "sample_size": sample,
            "split": json.dumps({"method": "time", "holdout_after_index": midpoint}),
            "created_at": stamp,
            "created_by": actor_uuid,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.replay_completed",
        resource_type="replay_run",
        resource_id=str(replay_id),
        created_by=actor_uuid,
        summary="shadow; weights unchanged",
    )
    return get_replay(connection, tenant_id, replay_id) or {}


def get_replay(
    connection: Connection, tenant_id: UUID, replay_id: UUID
) -> dict[str, Any] | None:
    set_tenant_guc(connection, tenant_id)
    replay = connection.execute(
        text(
            """
            SELECT * FROM intelligence.replay_runs
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": replay_id},
    ).mappings().fetchone()
    if replay is None:
        return None
    payload = dump_row(replay)
    report = connection.execute(
        text(
            """
            SELECT * FROM intelligence.calibration_reports
            WHERE tenant_id = :tenant_id AND replay_id = :id
            ORDER BY created_at DESC
            LIMIT 1
            """
        ),
        {"tenant_id": tenant_id, "id": replay_id},
    ).mappings().fetchone()
    payload["calibration"] = dump_row(report) if report else None
    payload["created_at"] = iso(payload.get("created_at"))
    payload["finished_at"] = iso(payload.get("finished_at"))
    return payload


def list_replays(connection: Connection, tenant_id: UUID) -> list[dict[str, Any]]:
    set_tenant_guc(connection, tenant_id)
    rows = connection.execute(
        text(
            """
            SELECT id FROM intelligence.replay_runs
            WHERE tenant_id = :tenant_id
            ORDER BY created_at DESC
            LIMIT 50
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        item = get_replay(connection, tenant_id, row.id)
        if item:
            out.append(item)
    return out
