"""Match events to unpublished OI definitions. Never Execute."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.ai.provider import complete, model_for
from itsm_api.modules.ai.types import (
    AGENT_VERSION,
    DEFAULT_PROVIDER,
    ProviderOutageError,
    parse_agent_output,
    redact,
)
from itsm_api.modules.events.service import get_event
from itsm_api.modules.intelligence.flags import require_oi_enabled
from itsm_api.modules.intelligence.scoring import (
    AMBIGUOUS_MIN,
    CANDIDATE_CAP,
    NO_STABLE_CODE,
    SCORING_PROFILE_ID,
    SCORING_PROFILE_VERSION,
    combine_factors,
    decide,
    discriminating_match,
    error_code_score,
    independent_scorecards,
    keyword_score,
    pattern_score,
    platform_conflict,
    platform_score,
    semantic_score,
)
from itsm_api.tenancy import set_tenant_guc

_CANDIDATE_SQL = """
    SELECT d.id AS definition_id,
           d.display_id,
           d.family,
           d.product_label,
           r.id AS revision_id,
           r.revision,
           r.error_code,
           r.message_pattern,
           r.category,
           r.probable_cause,
           r.recommended_action,
           r.auto_remediation
    FROM intelligence.definitions d
    JOIN intelligence.definition_revisions r
      ON r.tenant_id = d.tenant_id AND r.id = d.current_revision_id
    WHERE d.tenant_id = :tenant_id
      AND (
            (:error_code <> '' AND r.error_code = :error_code)
         OR (:platform <> '' AND lower(d.product_label) LIKE :platform_like)
         OR (
                char_length(r.message_pattern) >= 8
            AND r.message_pattern <> :no_code
            AND position(lower(r.message_pattern) IN lower(:blob)) > 0
         )
      )
    ORDER BY
      CASE WHEN :error_code <> '' AND r.error_code = :error_code THEN 0 ELSE 1 END,
      CASE WHEN :platform <> '' AND lower(d.product_label) LIKE :platform_like THEN 0 ELSE 1 END,
      d.display_id
    LIMIT :limit
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _dump(value: Any) -> str:
    return json.dumps(value, default=str)


def _text(*parts: Any) -> str:
    return " ".join(str(part).strip() for part in parts if part not in (None, ""))


def _event_code(event: dict[str, Any]) -> str:
    extensions = event.get("extensions") or {}
    labels = event.get("labels") or {}
    return str(extensions.get("error_code") or labels.get("error_code") or "").strip()


def _event_platform(event: dict[str, Any]) -> str:
    extensions = event.get("extensions") or {}
    labels = event.get("labels") or {}
    resource = event.get("resource") or {}
    return str(
        extensions.get("platform") or labels.get("platform") or resource.get("platform") or ""
    ).strip()


def _event_blob(event: dict[str, Any]) -> str:
    extensions = event.get("extensions") or {}
    raw = event.get("raw") or {}
    original = ""
    if isinstance(raw, dict):
        original = str(
            raw.get("original_message")
            or raw.get("message")
            or extensions.get("original_message")
            or ""
        )
    else:
        original = str(extensions.get("original_message") or "")
    blob = _text(event.get("summary"), original, extensions.get("short_description"))
    redacted = redact(blob)
    return str(redacted) if redacted is not None else ""


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped.lower()}%"


def retrieve_candidates(
    connection: Connection,
    tenant_id: UUID,
    event: dict[str, Any],
) -> list[dict[str, Any]]:
    code = _event_code(event)
    platform = _event_platform(event)
    blob = _event_blob(event)
    rows = connection.execute(
        text(_CANDIDATE_SQL),
        {
            "tenant_id": tenant_id,
            "error_code": code,
            "platform": platform,
            "platform_like": _like(platform) if platform else "%",
            "blob": blob or " ",
            "no_code": NO_STABLE_CODE,
            "limit": CANDIDATE_CAP,
        },
    ).mappings()
    return [dict(row) for row in rows]


def evaluate_llm(
    event: dict[str, Any],
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Mock gateway only. Missing candidate scores are abstention, not a guess."""
    allowed = {str(row["definition_id"]) for row in candidates}
    payload = redact(
        {
            "summary": event.get("summary") or "",
            "error_code": _event_code(event),
            "platform": _event_platform(event),
            "candidate_ids": sorted(allowed)[:CANDIDATE_CAP],
            "original_message": _event_blob(event),
        }
    )
    if not isinstance(payload, dict):
        payload = {"summary": ""}
    try:
        raw = complete(
            kind=DEFAULT_PROVIDER,
            enabled=True,
            agent="triage",
            payload=payload,
        )
    except ProviderOutageError:
        return {"status": "outage", "scores": {}, "model": None, "prompt_version": None}
    parsed = parse_agent_output(raw)
    if parsed is None:
        return {
            "status": "invalid",
            "scores": {},
            "model": model_for(DEFAULT_PROVIDER),
            "prompt_version": AGENT_VERSION,
        }
    scores: dict[str, float] = {}
    extra = raw.get("candidate_scores") if isinstance(raw, dict) else None
    if isinstance(extra, dict):
        for key, value in extra.items():
            if str(key) not in allowed:
                continue
            try:
                scores[str(key)] = max(0.0, min(100.0, float(value)))
            except (TypeError, ValueError):
                continue
    if not scores:
        return {
            "status": "abstained",
            "scores": {},
            "model": model_for(DEFAULT_PROVIDER),
            "prompt_version": AGENT_VERSION,
        }
    return {
        "status": "scored",
        "scores": scores,
        "model": model_for(DEFAULT_PROVIDER),
        "prompt_version": AGENT_VERSION,
    }


def score_candidate(
    event: dict[str, Any],
    candidate: dict[str, Any],
    llm: dict[str, Any],
) -> dict[str, Any] | None:
    product = str(candidate.get("product_label") or "")
    platform = _event_platform(event)
    if platform and platform_conflict(platform, product):
        return None
    blob = _event_blob(event)
    def_code = str(candidate.get("error_code") or "")
    pattern = str(candidate.get("message_pattern") or "")
    category = str(candidate.get("category") or "")
    definition_text = _text(pattern, candidate.get("probable_cause"), category)
    definition_id = str(candidate["definition_id"])
    llm_scores = llm.get("scores") or {}
    llm_value: float | None
    if llm.get("status") == "scored" and definition_id in llm_scores:
        llm_value = float(llm_scores[definition_id])
    else:
        llm_value = None
    factors: dict[str, float | None] = {
        "error_code": error_code_score(_event_code(event), def_code),
        "platform": platform_score(platform, product),
        "keywords": keyword_score(blob, pattern, category),
        "pattern": pattern_score(blob, pattern),
        "semantic": semantic_score(blob, definition_text),
        "llm": llm_value,
        "historical": None,
        "environmental": None,
    }
    combined = combine_factors(factors)
    return {
        "definition_id": definition_id,
        "revision_id": str(candidate["revision_id"]),
        "display_id": candidate.get("display_id"),
        "product_label": product,
        "family": candidate.get("family"),
        "error_code": def_code,
        "auto_remediation": candidate.get("auto_remediation"),
        "factor_scores": factors,
        "identification_score": combined["score"],
        "evidence_coverage": combined["coverage"],
        "discriminating": discriminating_match(factors),
    }


def _margin(ranked: list[dict[str, Any]]) -> float:
    if not ranked:
        return 0.0
    if len(ranked) == 1:
        return 100.0
    return round(
        float(ranked[0]["identification_score"]) - float(ranked[1]["identification_score"]),
        2,
    )


def _next_display_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO intelligence.assessment_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = intelligence.assessment_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"OI-ASM-{int(row.last_value):07d}"


def _insert_assessment(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor_id: UUID,
    event_id: UUID,
    decision: str,
    matched: dict[str, Any] | None,
    ranked: list[dict[str, Any]],
    margin: float,
    llm: dict[str, Any],
    missing: list[str],
    contradictions: list[str],
) -> dict[str, Any]:
    assessment_id = uuid4()
    display_id = _next_display_id(connection, tenant_id)
    now = datetime.now(UTC)
    top = matched or (ranked[0] if ranked else None)
    identification = {
        "score": top["identification_score"] if top else None,
        "coverage": top["evidence_coverage"] if top else 0.0,
        "margin": margin,
        "factors": top["factor_scores"] if top else {},
        "profile_id": SCORING_PROFILE_ID,
        "profile_version": SCORING_PROFILE_VERSION,
    }
    scorecards = independent_scorecards(identification)
    llm_score = None
    if top is not None:
        llm_score = (top.get("factor_scores") or {}).get("llm")
    connection.execute(
        text(
            """
            INSERT INTO intelligence.assessments (
                id, tenant_id, event_id, display_id, decision,
                matched_definition_id, matched_revision_id,
                identification_score, evidence_coverage, confidence_margin,
                factor_scores, scorecards, candidates, missing_evidence,
                contradictions, scoring_profile_id, scoring_profile_version,
                llm_status, llm_score, ai_model_id, ai_prompt_version,
                auto_remediation, created_at, created_by
            ) VALUES (
                :id, :tenant_id, :event_id, :display_id, :decision,
                :matched_definition_id, :matched_revision_id,
                :identification_score, :evidence_coverage, :confidence_margin,
                CAST(:factor_scores AS jsonb), CAST(:scorecards AS jsonb),
                CAST(:candidates AS jsonb), CAST(:missing_evidence AS jsonb),
                CAST(:contradictions AS jsonb), :scoring_profile_id,
                :scoring_profile_version, :llm_status, :llm_score,
                :ai_model_id, :ai_prompt_version, :auto_remediation,
                :created_at, :created_by
            )
            """
        ),
        {
            "id": assessment_id,
            "tenant_id": tenant_id,
            "event_id": event_id,
            "display_id": display_id,
            "decision": decision,
            "matched_definition_id": UUID(top["definition_id"])
            if top and decision in {"IDENTIFIED", "AMBIGUOUS"}
            else None,
            "matched_revision_id": UUID(top["revision_id"])
            if top and decision in {"IDENTIFIED", "AMBIGUOUS"}
            else None,
            "identification_score": top["identification_score"] if top else None,
            "evidence_coverage": top["evidence_coverage"] if top else 0,
            "confidence_margin": margin,
            "factor_scores": _dump(top["factor_scores"] if top else {}),
            "scorecards": _dump(scorecards),
            "candidates": _dump(
                [
                    {
                        "definition_id": row["definition_id"],
                        "display_id": row["display_id"],
                        "product_label": row["product_label"],
                        "identification_score": row["identification_score"],
                        "evidence_coverage": row["evidence_coverage"],
                    }
                    for row in ranked[:10]
                ]
            ),
            "missing_evidence": _dump(missing),
            "contradictions": _dump(contradictions),
            "scoring_profile_id": SCORING_PROFILE_ID,
            "scoring_profile_version": SCORING_PROFILE_VERSION,
            "llm_status": llm.get("status") or "abstained",
            "llm_score": llm_score,
            "ai_model_id": llm.get("model"),
            "ai_prompt_version": llm.get("prompt_version"),
            "auto_remediation": top.get("auto_remediation")
            if top and decision in {"IDENTIFIED", "AMBIGUOUS"}
            else None,
            "created_at": now,
            "created_by": actor_id,
        },
    )
    return {
        "id": str(assessment_id),
        "display_id": display_id,
        "tenant_id": str(tenant_id),
        "event_id": str(event_id),
        "decision": decision,
        "matched_definition_id": str(top["definition_id"])
        if top and decision in {"IDENTIFIED", "AMBIGUOUS"}
        else None,
        "identification_score": top["identification_score"] if top else None,
        "evidence_coverage": top["evidence_coverage"] if top else 0.0,
        "confidence_margin": margin,
        "scorecards": scorecards,
        "llm_status": llm.get("status") or "abstained",
        "llm_score": llm_score,
        "auto_remediation": top.get("auto_remediation")
        if top and decision in {"IDENTIFIED", "AMBIGUOUS"}
        else None,
        "scoring_profile_id": SCORING_PROFILE_ID,
        "candidates": ranked[:10],
    }


def identify_event(
    connection: Connection,
    *,
    tenant_id: UUID,
    event_id: UUID,
    actor: str,
    llm_evaluator: Any | None = None,
) -> dict[str, Any]:
    """Store one append-only assessment. Does not call Execute."""
    require_oi_enabled()
    set_tenant_guc(connection, tenant_id)
    actor_id = _actor_id(connection, actor)
    event = get_event(connection, tenant_id, event_id)
    llm: dict[str, Any] = {
        "status": "abstained",
        "scores": {},
        "model": None,
        "prompt_version": None,
    }
    if event is None:
        return {
            "id": None,
            "display_id": None,
            "tenant_id": str(tenant_id),
            "event_id": str(event_id),
            "decision": "FAILED",
            "matched_definition_id": None,
            "identification_score": None,
            "evidence_coverage": 0.0,
            "confidence_margin": 0.0,
            "scorecards": independent_scorecards(
                {
                    "score": None,
                    "coverage": 0.0,
                    "margin": 0.0,
                    "factors": {},
                    "profile_id": SCORING_PROFILE_ID,
                    "profile_version": SCORING_PROFILE_VERSION,
                }
            ),
            "llm_status": "abstained",
            "llm_score": None,
            "auto_remediation": None,
            "scoring_profile_id": SCORING_PROFILE_ID,
            "candidates": [],
        }

    retrieved = retrieve_candidates(connection, tenant_id, event)
    evaluator = llm_evaluator or evaluate_llm
    llm = evaluator(event, retrieved)
    ranked: list[dict[str, Any]] = []
    contradictions: list[str] = []
    for candidate in retrieved:
        platform = _event_platform(event)
        if platform and platform_conflict(platform, str(candidate.get("product_label") or "")):
            contradictions.append(
                f"platform {platform} vs {candidate.get('product_label')}"
            )
            continue
        scored = score_candidate(event, candidate, llm)
        if scored is not None:
            ranked.append(scored)
    ranked.sort(
        key=lambda row: (
            float(row["identification_score"]),
            float(row["evidence_coverage"]),
            row["discriminating"],
        ),
        reverse=True,
    )
    margin = _margin(ranked)
    top = ranked[0] if ranked else None
    missing = [
        name
        for name in ("error_code", "platform", "llm", "historical", "environmental")
        if top is None or top["factor_scores"].get(name) is None
    ]
    if top is None:
        decision = "UNKNOWN"
    else:
        decision = decide(
            score=float(top["identification_score"]),
            coverage=float(top["evidence_coverage"]),
            margin=margin,
            discriminating=bool(top["discriminating"]),
            candidate_count=len(ranked),
        )
        if decision == "IDENTIFIED" and float(top["identification_score"]) < AMBIGUOUS_MIN:
            decision = "UNKNOWN"
    return _insert_assessment(
        connection,
        tenant_id=tenant_id,
        actor_id=actor_id,
        event_id=event_id,
        decision=decision,
        matched=top,
        ranked=ranked,
        margin=margin,
        llm=llm,
        missing=missing,
        contradictions=contradictions,
    )


def list_assessments_for_event(
    connection: Connection,
    tenant_id: UUID,
    event_id: UUID,
) -> list[dict[str, Any]]:
    set_tenant_guc(connection, tenant_id)
    rows = connection.execute(
        text(
            """
            SELECT id, display_id, decision, identification_score, llm_status,
                   llm_score, created_at
            FROM intelligence.assessments
            WHERE tenant_id = :tenant_id AND event_id = :event_id
            ORDER BY created_at ASC, display_id ASC
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).mappings()
    return [dict(row) for row in rows]
