"""Grounded drafts and solution review. Publication is not execution authorization."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.knowledge.service import (
    _expired,
    _insert_revision_graph,
    _load,
    _validate_body,
    article_payload,
    create_article,
    get_article,
    search_articles,
)
from itsm_api.modules.knowledge.types import (
    REVIEW_ACTIONS,
    KnowledgeCitationError,
    KnowledgeTransitionError,
    KnowledgeValidationError,
    validate_lifecycle_transition,
)
from itsm_api.modules.outbox.service import enqueue

DRAFT_CREATED = "knowledge.draft_created"
PUBLISHED_TYPE = "knowledge.published"
SOLUTION_GENERATED = "solution.generated"
SOLUTION_REVIEW_REQUESTED = "solution.review_requested"
SOLUTION_APPROVED = "solution.approved"
SOLUTION_REJECTED = "solution.rejected"

_SOL_SELECT = """
    SELECT id, tenant_id, display_id, investigation_id, incident_id, article_id,
           recommended_article_id, state, citations, uncertainty, missing_evidence,
           diagnostic_procedure, proposed_resolution, error_code, error_detail,
           created_at, updated_at, record_version
    FROM knowledge.solutions
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _next_solution_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO knowledge.solution_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = knowledge.solution_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"SOL-{int(row.last_value):07d}"


def _reviews(connection: Connection, tenant_id: UUID, solution_id: UUID) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT id, action, reason, created_at, created_by
            FROM knowledge.solution_reviews
            WHERE tenant_id = :tenant_id AND solution_id = :solution_id
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"tenant_id": tenant_id, "solution_id": solution_id},
    ).fetchall()
    return [
        {
            "id": str(row.id),
            "action": row.action,
            "reason": row.reason,
            "created_at": _iso(row.created_at),
        }
        for row in rows
    ]


def solution_payload(connection: Connection, row: Any) -> dict[str, Any]:
    error = None
    if row.error_code:
        error = {
            "type": f"https://itsm.local/problems/{row.error_code.replace('_', '-')}",
            "title": "Solution failed",
            "status": 422,
            "code": row.error_code,
            "detail": row.error_detail,
        }
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "investigation_id": str(row.investigation_id) if row.investigation_id else None,
        "incident_id": str(row.incident_id) if row.incident_id else None,
        "article_id": str(row.article_id),
        "recommended_article_id": (
            str(row.recommended_article_id) if row.recommended_article_id else None
        ),
        "recommended": row.recommended_article_id is not None,
        "state": row.state,
        "citations": _load(row.citations) or [],
        "uncertainty": row.uncertainty,
        "missing_evidence": _load(row.missing_evidence) or [],
        "diagnostic_procedure": row.diagnostic_procedure or "",
        "proposed_resolution": row.proposed_resolution or "",
        "reviews": _reviews(connection, row.tenant_id, row.id),
        "error": error,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_solution(
    connection: Connection, tenant_id: UUID, solution_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SOL_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": solution_id},
    ).fetchone()
    return solution_payload(connection, row) if row else None


def list_solutions(
    connection: Connection,
    tenant_id: UUID,
    *,
    after: UUID | None,
    limit: int,
) -> list[dict[str, Any]]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _SOL_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return [solution_payload(connection, row) for row in connection.execute(text(sql), params)]


def find_solution_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            "SELECT solution_id FROM knowledge.solution_idempotency_keys "
            "WHERE tenant_id = :tenant_id AND key = :key"
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_solution(connection, tenant_id, row.solution_id)


def find_solution_for_investigation(
    connection: Connection, tenant_id: UUID, investigation_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            _SOL_SELECT
            + " WHERE tenant_id = :tenant_id AND investigation_id = :investigation_id"
        ),
        {"tenant_id": tenant_id, "investigation_id": investigation_id},
    ).fetchone()
    return solution_payload(connection, row) if row else None


def _parse_uuid_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        raise KnowledgeValidationError("citations must be an array of UUID strings")
    values: list[str] = []
    for item in raw:
        try:
            values.append(str(UUID(str(item))))
        except (ValueError, TypeError) as exc:
            raise KnowledgeCitationError("citations must be UUID strings") from exc
    return values


def _revision_citable(connection: Connection, tenant_id: UUID, revision_id: UUID) -> bool:
    row = connection.execute(
        text(
            """
            SELECT a.lifecycle, a.expiry, r.expiry AS revision_expiry
            FROM knowledge.revisions r
            JOIN knowledge.articles a
              ON a.tenant_id = r.tenant_id AND a.id = r.article_id
            WHERE r.tenant_id = :tenant_id AND r.id = :revision_id
            """
        ),
        {"tenant_id": tenant_id, "revision_id": revision_id},
    ).fetchone()
    if row is None:
        return False
    if row.lifecycle not in {"published", "approved"}:
        return False
    if _expired(row.expiry) or _expired(row.revision_expiry):
        return False
    return True


def _link_incident(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID | None,
    article_id: UUID,
    solution_id: UUID,
    actor_id: UUID,
) -> None:
    if incident_id is None:
        return
    connection.execute(
        text(
            """
            INSERT INTO knowledge.incident_links (
                tenant_id, incident_id, article_id, solution_id, created_at, created_by
            )
            VALUES (
                :tenant_id, :incident_id, :article_id, :solution_id, now(), :actor_id
            )
            ON CONFLICT (tenant_id, incident_id, article_id) DO UPDATE
            SET solution_id = EXCLUDED.solution_id
            """
        ),
        {
            "tenant_id": tenant_id,
            "incident_id": incident_id,
            "article_id": article_id,
            "solution_id": solution_id,
            "actor_id": actor_id,
        },
    )


def _bump_outcome(
    connection: Connection,
    *,
    tenant_id: UUID,
    article_id: UUID,
    actor_id: UUID,
    recommended: bool,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO knowledge.outcomes (
                tenant_id, article_id, recommended_count, selected_count,
                success_count, failure_count,
                created_at, created_by, updated_at, updated_by
            )
            VALUES (
                :tenant_id, :article_id, :recommended, 0, 0, 0,
                now(), :actor_id, now(), :actor_id
            )
            ON CONFLICT (tenant_id, article_id) DO UPDATE
            SET recommended_count = knowledge.outcomes.recommended_count + :recommended,
                updated_at = now(),
                updated_by = :actor_id
            """
        ),
        {
            "tenant_id": tenant_id,
            "article_id": article_id,
            "recommended": 1 if recommended else 0,
            "actor_id": actor_id,
        },
    )


def _insert_solution(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    actor_id: UUID,
    investigation_id: UUID | None,
    incident_id: UUID | None,
    article_id: UUID,
    recommended_article_id: UUID | None,
    state: str,
    citations: list[str],
    uncertainty: str,
    missing_evidence: list[str],
    diagnostic_procedure: str,
    proposed_resolution: str,
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    solution_id = uuid4()
    display_id = _next_solution_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO knowledge.solutions (
                id, tenant_id, display_id, investigation_id, incident_id, article_id,
                recommended_article_id, state, citations, uncertainty, missing_evidence,
                diagnostic_procedure, proposed_resolution, error_code, error_detail,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :investigation_id, :incident_id, :article_id,
                :recommended_article_id, :state, CAST(:citations AS jsonb), :uncertainty,
                CAST(:missing_evidence AS jsonb), :diagnostic_procedure, :proposed_resolution,
                NULL, NULL,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": solution_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "investigation_id": investigation_id,
            "incident_id": incident_id,
            "article_id": article_id,
            "recommended_article_id": recommended_article_id,
            "state": state,
            "citations": json.dumps(citations),
            "uncertainty": uncertainty,
            "missing_evidence": json.dumps(missing_evidence),
            "diagnostic_procedure": diagnostic_procedure,
            "proposed_resolution": proposed_resolution,
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO knowledge.solution_idempotency_keys (
                    tenant_id, key, solution_id, created_at
                )
                VALUES (:tenant_id, :key, :solution_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "solution_id": solution_id,
            },
        )
    _link_incident(
        connection,
        tenant_id=tenant_id,
        incident_id=incident_id,
        article_id=article_id,
        solution_id=solution_id,
        actor_id=actor_id,
    )
    _bump_outcome(
        connection,
        tenant_id=tenant_id,
        article_id=article_id,
        actor_id=actor_id,
        recommended=recommended_article_id is not None,
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action=SOLUTION_GENERATED,
        resource_type="knowledge.solutions",
        resource_id=str(solution_id),
        correlation_id=correlation_id,
        summary=f"{display_id} state={state}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=SOLUTION_GENERATED,
        aggregate_id=solution_id,
        correlation_id=correlation_id,
        payload={"state": state, "article_id": str(article_id)},
        created_by=actor_id,
    )
    if state == "generated":
        record_event(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            action=DRAFT_CREATED,
            resource_type="knowledge.articles",
            resource_id=str(article_id),
            correlation_id=correlation_id,
            summary=f"Draft from {display_id}",
            created_by=actor_id,
        )
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=DRAFT_CREATED,
            aggregate_id=article_id,
            correlation_id=correlation_id,
            payload={"solution_id": str(solution_id)},
            created_by=actor_id,
        )
    created = get_solution(connection, tenant_id, solution_id)
    assert created is not None
    return created


def generate_from_investigation(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    from itsm_api.modules.ai.investigations import get_investigation
    from itsm_api.modules.ai.types import DENIED_TOOLS, allowed_tools

    payload = dict(body or {})
    payload.pop("tenant_id", None)
    injected_tools = payload.pop("tools", None)
    if isinstance(injected_tools, list):
        allow = allowed_tools("documentation") | allowed_tools("investigation")
        if any(str(tool) in DENIED_TOOLS or str(tool) not in allow for tool in injected_tools):
            injected_tools = []
    raw_id = payload.get("investigation_id")
    if not raw_id:
        raise KnowledgeValidationError("investigation_id is required")
    try:
        investigation_id = UUID(str(raw_id))
    except (ValueError, TypeError) as exc:
        raise KnowledgeValidationError("investigation_id must be a UUID") from exc
    existing = find_solution_for_investigation(connection, tenant_id, investigation_id)
    if existing is not None:
        return existing
    investigation = get_investigation(connection, tenant_id, investigation_id)
    if investigation is None:
        raise LookupError("investigation not found")
    allowed_citations = {str(item) for item in (investigation.get("citation_revision_ids") or [])}
    allowed_citations.add(investigation["id"])
    requested = _parse_uuid_list(
        payload.get("citations") or payload.get("citation_revision_ids")
    )
    for citation in requested:
        if citation not in allowed_citations:
            raise KnowledgeCitationError(
                "citation is not in the investigation retrieval set"
            )
    grounded: list[str] = []
    for raw in investigation.get("citation_revision_ids") or []:
        try:
            revision_id = UUID(str(raw))
        except (ValueError, TypeError):
            continue
        if _revision_citable(connection, tenant_id, revision_id):
            grounded.append(str(revision_id))
    context = investigation.get("extracted_context") or {}
    error_codes = [str(code) for code in (context.get("error_codes") or [])]
    query = str(context.get("symptoms") or context.get("summary") or "")
    hits: list[dict[str, Any]] = []
    if query or error_codes:
        hits = search_articles(
            connection,
            tenant_id,
            query=query or " ".join(error_codes),
            error_codes=error_codes,
            platform=None,
            version=None,
        )
    recommended = None
    for hit in hits:
        if hit.get("expired"):
            continue
        breakdown = hit.get("score_breakdown") or {}
        if breakdown.get("exact_error") == 1.0:
            recommended = hit
            break
    actor_id = _actor_id(connection, actor)
    incident_raw = investigation.get("incident_id")
    incident_id = UUID(str(incident_raw)) if incident_raw else None
    missing = list(investigation.get("missing_evidence") or [])
    citations = list(grounded)
    citations.append(investigation["id"])

    if recommended is not None:
        article_id = UUID(str(recommended["id"]))
        article = get_article(connection, tenant_id, article_id)
        assert article is not None
        if article.get("expired"):
            recommended = None
        else:
            return _insert_solution(
                connection,
                tenant_id=tenant_id,
                actor=actor,
                actor_id=actor_id,
                investigation_id=investigation_id,
                incident_id=incident_id,
                article_id=article_id,
                recommended_article_id=article_id,
                state="recommended",
                citations=citations if grounded else [str(article.get("current_revision_id"))],
                uncertainty=(
                    "Compatible published article recommended; no duplicate draft was created."
                ),
                missing_evidence=missing,
                diagnostic_procedure=str(article.get("diagnostic_procedure") or ""),
                proposed_resolution=str(article.get("proposed_resolution") or ""),
                idempotency_key=idempotency_key,
                correlation_id=correlation_id,
            )

    # Grounded draft: never copy invented procedures from the request or model.
    if not grounded:
        missing = list(dict.fromkeys([*missing, "compatible published knowledge"]))
    uncertainty = (
        "No compatible published article; diagnostic procedure was not invented."
        if not grounded
        else "Grounded in retrieved revision IDs; model output is untrusted."
    )
    title = str(context.get("summary") or investigation.get("display_id") or "Investigation draft")
    article = create_article(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        body={
            "title": f"Draft: {title}"[:200],
            "symptoms": str(context.get("symptoms") or title),
            "keywords": " ".join(context.get("keywords") or []),
            "error_codes": error_codes,
            "hypotheses": list(investigation.get("hypotheses") or []),
            "diagnostic_procedure": "",
            "proposed_resolution": "",
            "evidence_references": citations,
            "author_model_provenance": "itsm-mock/0.1.0 investigation",
            "uncertainty": uncertainty,
            "lifecycle": "draft",
        },
        idempotency_key=None,
        correlation_id=correlation_id,
    )
    return _insert_solution(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        actor_id=actor_id,
        investigation_id=investigation_id,
        incident_id=incident_id,
        article_id=UUID(article["id"]),
        recommended_article_id=None,
        state="generated",
        citations=citations,
        uncertainty=uncertainty,
        missing_evidence=missing,
        diagnostic_procedure="",
        proposed_resolution="",
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
    )


def review_solution(
    connection: Connection,
    *,
    tenant_id: UUID,
    solution_id: UUID,
    actor: str,
    body: dict[str, Any],
    correlation_id: UUID | None,
) -> dict[str, Any]:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    if payload.get("action") == "authorize_execution" or payload.get("authorize_execution"):
        raise KnowledgeValidationError(
            "authorize_execution is not allowed; publication is not execution authorization"
        )
    action = str(payload.get("action") or "").strip()
    if action not in REVIEW_ACTIONS:
        raise KnowledgeValidationError(
            "action must be request_changes, approve_documentation, or reject"
        )
    current = get_solution(connection, tenant_id, solution_id)
    if current is None:
        raise LookupError("solution not found")
    actor_id = _actor_id(connection, actor)
    reason = payload.get("reason")
    if action in {"reject", "request_changes"} and not (reason and str(reason).strip()):
        raise KnowledgeValidationError("reason is required")
    if action == "approve_documentation":
        new_state = "approved"
        event_type = SOLUTION_APPROVED
    elif action == "reject":
        new_state = "rejected"
        event_type = SOLUTION_REJECTED
    else:
        new_state = "changes_requested"
        event_type = SOLUTION_REVIEW_REQUESTED
    connection.execute(
        text(
            """
            INSERT INTO knowledge.solution_reviews (
                id, tenant_id, solution_id, action, reason, created_at, created_by
            )
            VALUES (:id, :tenant_id, :solution_id, :action, :reason, now(), :actor_id)
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "solution_id": solution_id,
            "action": action,
            "reason": str(reason).strip() if reason else None,
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            UPDATE knowledge.solutions
            SET state = :state,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "state": new_state,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": solution_id,
        },
    )
    article_id = UUID(current["article_id"])
    if action in {"reject", "request_changes"} and not current["recommended"]:
        connection.execute(
            text(
                """
                UPDATE knowledge.articles
                SET lifecycle = 'draft',
                    updated_at = now(),
                    updated_by = :actor_id,
                    record_version = record_version + 1
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"actor_id": actor_id, "tenant_id": tenant_id, "id": article_id},
        )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action=event_type,
        resource_type="knowledge.solutions",
        resource_id=str(solution_id),
        correlation_id=correlation_id,
        summary=f"{current['display_id']} {action}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=event_type,
        aggregate_id=solution_id,
        correlation_id=correlation_id,
        payload={"action": action, "state": new_state},
        created_by=actor_id,
    )
    updated = get_solution(connection, tenant_id, solution_id)
    assert updated is not None
    return updated


def transition_article(
    connection: Connection,
    *,
    tenant_id: UUID,
    article_id: UUID,
    actor: str,
    target: str,
    reason: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    current = get_article(connection, tenant_id, article_id)
    if current is None:
        raise LookupError("article not found")
    validate_lifecycle_transition(current["lifecycle"], target, reason=reason)
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE knowledge.articles
            SET lifecycle = :lifecycle,
                last_verified_at = CASE
                    WHEN :lifecycle = 'published' THEN now()
                    ELSE last_verified_at
                END,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "lifecycle": target,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": article_id,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="knowledge.article_transitioned",
        resource_type="knowledge.articles",
        resource_id=str(article_id),
        correlation_id=correlation_id,
        summary=f"{current['display_id']} {current['lifecycle']} → {target}",
        created_by=actor_id,
    )
    if target == "published":
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=PUBLISHED_TYPE,
            aggregate_id=article_id,
            correlation_id=correlation_id,
            payload={"from": current["lifecycle"], "to": target},
            created_by=actor_id,
        )
    updated = get_article(connection, tenant_id, article_id)
    assert updated is not None
    return updated


def edit_article(
    connection: Connection,
    *,
    tenant_id: UUID,
    article_id: UUID,
    actor: str,
    body: dict[str, Any],
    expected_version: int,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    current = connection.execute(
        text(
            """
            SELECT a.id, a.tenant_id, a.display_id, a.lifecycle, a.visibility,
                   a.current_revision_id, a.expiry, a.last_verified_at, a.uncertainty,
                   a.known_error_problem_id, a.created_at, a.updated_at, a.record_version,
                   r.revision, r.title, r.symptoms, r.keywords, r.platform, r.version,
                   r.impact, r.hypotheses, r.confirmed_cause, r.prerequisites,
                   r.diagnostic_procedure, r.proposed_resolution, r.artifact_revision,
                   r.risks, r.rollback_applicability, r.validation_criteria,
                   r.evidence_references, r.author_model_provenance, r.reviewer,
                   r.review_date, r.expiry AS revision_expiry, r.visibility AS revision_visibility
            FROM knowledge.articles a
            LEFT JOIN knowledge.revisions r
              ON r.tenant_id = a.tenant_id AND r.id = a.current_revision_id
            WHERE a.tenant_id = :tenant_id AND a.id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": article_id},
    ).fetchone()
    if current is None:
        raise LookupError("article not found")
    if int(current.record_version) != expected_version:
        raise KnowledgeTransitionError("record_version mismatch")
    payload = article_payload(connection, current)
    merged = {
        "title": payload.get("title"),
        "symptoms": payload.get("symptoms"),
        "keywords": payload.get("keywords"),
        "platform": payload.get("platform"),
        "version": payload.get("version"),
        "impact": payload.get("impact"),
        "hypotheses": payload.get("hypotheses"),
        "confirmed_cause": payload.get("confirmed_cause"),
        "prerequisites": payload.get("prerequisites"),
        "diagnostic_procedure": payload.get("diagnostic_procedure"),
        "proposed_resolution": payload.get("proposed_resolution"),
        "artifact_revision": payload.get("artifact_revision"),
        "risks": payload.get("risks"),
        "rollback_applicability": payload.get("rollback_applicability"),
        "validation_criteria": payload.get("validation_criteria"),
        "evidence_references": payload.get("evidence_references"),
        "author_model_provenance": payload.get("author_model_provenance"),
        "reviewer": payload.get("reviewer"),
        "visibility": payload.get("visibility"),
        "lifecycle": payload.get("lifecycle"),
        "expiry": payload.get("expiry"),
        "error_codes": payload.get("error_codes"),
        "uncertainty": payload.get("uncertainty"),
    }
    merged.update({key: value for key, value in body.items() if key != "tenant_id"})
    cleaned = _validate_body(merged)
    actor_id = _actor_id(connection, actor)
    _insert_revision_graph(
        connection,
        tenant_id=tenant_id,
        actor_id=actor_id,
        article_id=article_id,
        cleaned=cleaned,
    )
    if current.lifecycle == "published":
        connection.execute(
            text(
                """
                UPDATE knowledge.articles
                SET lifecycle = 'revalidation_required',
                    updated_at = now(),
                    updated_by = :actor_id
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"actor_id": actor_id, "tenant_id": tenant_id, "id": article_id},
        )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="knowledge.article_revised",
        resource_type="knowledge.articles",
        resource_id=str(article_id),
        correlation_id=correlation_id,
        summary=f"{current.display_id} new immutable revision",
        created_by=actor_id,
    )
    updated = get_article(connection, tenant_id, article_id)
    assert updated is not None
    return updated
