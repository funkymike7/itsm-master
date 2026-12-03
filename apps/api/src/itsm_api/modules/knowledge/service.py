"""Knowledge writes share a transaction with audit. Revisions are immutable."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.knowledge.types import (
    EMBEDDING_DIM,
    EMBEDDING_MODEL_ID,
    HISTORICAL_SUCCESS_DEFAULT,
    LIFECYCLES,
    MAX_ERROR_CODES,
    VISIBILITIES,
    KnowledgeValidationError,
    cosine_similarity,
    embed_text,
    environment_compatible,
    environment_score,
    exact_error_hit,
    freshness_score,
    hybrid_score,
    vector_literal,
)

_ARTICLE_SELECT = """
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
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _next_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO knowledge.display_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = knowledge.display_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"KB-{int(row.last_value):07d}"


def _dump(value: Any) -> str:
    return json.dumps(value if value is not None else [])


def _load(value: Any) -> Any:
    if value is None:
        return []
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _as_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    return None


def _expired(expiry: Any, *, now: datetime | None = None) -> bool:
    parsed = _as_utc(expiry)
    if parsed is None:
        return False
    current = now or datetime.now(UTC)
    return parsed <= current


def _error_codes(connection: Connection, tenant_id: UUID, revision_id: UUID) -> list[str]:
    rows = connection.execute(
        text(
            """
            SELECT code FROM knowledge.error_codes
            WHERE tenant_id = :tenant_id AND revision_id = :revision_id
            ORDER BY code
            """
        ),
        {"tenant_id": tenant_id, "revision_id": revision_id},
    ).fetchall()
    return [row.code for row in rows]


def article_payload(connection: Connection, row: Any) -> dict[str, Any]:
    revision_id = row.current_revision_id
    codes = (
        _error_codes(connection, row.tenant_id, revision_id) if revision_id is not None else []
    )
    expiry = row.expiry or getattr(row, "revision_expiry", None)
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "lifecycle": row.lifecycle,
        "visibility": row.visibility,
        "current_revision_id": str(revision_id) if revision_id else None,
        "revision": int(row.revision) if getattr(row, "revision", None) is not None else None,
        "title": row.title,
        "symptoms": row.symptoms,
        "keywords": row.keywords,
        "error_codes": codes,
        "platform": row.platform,
        "version": row.version,
        "impact": row.impact,
        "hypotheses": _load(row.hypotheses),
        "confirmed_cause": row.confirmed_cause,
        "prerequisites": row.prerequisites,
        "diagnostic_procedure": row.diagnostic_procedure,
        "proposed_resolution": row.proposed_resolution,
        "artifact_revision": row.artifact_revision,
        "risks": row.risks,
        "rollback_applicability": row.rollback_applicability,
        "validation_criteria": row.validation_criteria,
        "evidence_references": _load(row.evidence_references),
        "author_model_provenance": row.author_model_provenance,
        "reviewer": row.reviewer,
        "review_date": _iso(row.review_date),
        "uncertainty": getattr(row, "uncertainty", None),
        "expiry": _iso(expiry),
        "expired": _expired(expiry),
        "last_verified_at": _iso(row.last_verified_at),
        "known_error_problem_id": row.known_error_problem_id,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_article(
    connection: Connection, tenant_id: UUID, article_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_ARTICLE_SELECT + " WHERE a.tenant_id = :tenant_id AND a.id = :id"),
        {"tenant_id": tenant_id, "id": article_id},
    ).fetchone()
    return article_payload(connection, row) if row else None


def list_articles(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[dict[str, Any]]:
    clauses = ["a.tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("a.id > :after")
        params["after"] = after
    sql = (
        _ARTICLE_SELECT
        + " WHERE "
        + " AND ".join(clauses)
        + " ORDER BY a.id ASC LIMIT :limit"
    )
    rows = connection.execute(text(sql), params).fetchall()
    return [article_payload(connection, row) for row in rows]


def find_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            "SELECT article_id FROM knowledge.idempotency_keys "
            "WHERE tenant_id = :tenant_id AND key = :key"
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_article(connection, tenant_id, row.article_id)


def _parse_codes(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        items = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, list):
        items = [str(item).strip() for item in raw]
    else:
        raise KnowledgeValidationError("error_codes must be an array of strings")
    codes = [item for item in items if item]
    if len(codes) > MAX_ERROR_CODES:
        raise KnowledgeValidationError(f"error_codes cannot exceed {MAX_ERROR_CODES}")
    return codes


def _parse_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(item) for item in raw]
    if isinstance(raw, str) and raw.strip():
        return [raw.strip()]
    return []


def _validate_body(body: dict[str, Any]) -> dict[str, Any]:
    title = str(body.get("title") or "").strip()
    if not title:
        raise KnowledgeValidationError("title is required")
    visibility = str(body.get("visibility") or "internal").strip().lower()
    if visibility not in VISIBILITIES:
        raise KnowledgeValidationError(f"visibility must be one of {', '.join(VISIBILITIES)}")
    lifecycle = str(body.get("lifecycle") or "draft").strip().lower()
    if lifecycle not in LIFECYCLES:
        raise KnowledgeValidationError(f"lifecycle must be one of {', '.join(LIFECYCLES)}")
    expiry = body.get("expiry")
    expiry_at = None
    if expiry not in (None, ""):
        text_value = str(expiry).strip()
        if text_value.endswith("Z"):
            text_value = text_value[:-1] + "+00:00"
        try:
            expiry_at = datetime.fromisoformat(text_value)
        except ValueError as exc:
            raise KnowledgeValidationError("expiry must be an ISO-8601 timestamp") from exc
        if expiry_at.tzinfo is None:
            expiry_at = expiry_at.replace(tzinfo=UTC)
    return {
        "title": title,
        "symptoms": str(body.get("symptoms") or ""),
        "keywords": str(body.get("keywords") or ""),
        "platform": (str(body["platform"]).strip() if body.get("platform") else None),
        "version": (str(body["version"]).strip() if body.get("version") else None),
        "impact": str(body.get("impact") or ""),
        "hypotheses": _parse_list(body.get("hypotheses")),
        "confirmed_cause": (str(body["confirmed_cause"]) if body.get("confirmed_cause") else None),
        "prerequisites": str(body.get("prerequisites") or ""),
        "diagnostic_procedure": str(body.get("diagnostic_procedure") or ""),
        "proposed_resolution": str(body.get("proposed_resolution") or ""),
        "artifact_revision": (
            str(body["artifact_revision"]) if body.get("artifact_revision") else None
        ),
        "risks": str(body.get("risks") or ""),
        "rollback_applicability": str(body.get("rollback_applicability") or ""),
        "validation_criteria": str(body.get("validation_criteria") or ""),
        "evidence_references": _parse_list(body.get("evidence_references")),
        "author_model_provenance": (
            str(body["author_model_provenance"])
            if body.get("author_model_provenance")
            else None
        ),
        "reviewer": (str(body["reviewer"]) if body.get("reviewer") else None),
        "visibility": visibility,
        "lifecycle": lifecycle,
        "expiry": expiry_at,
        "known_error_problem_id": (
            str(body["known_error_problem_id"]) if body.get("known_error_problem_id") else None
        ),
        "error_codes": _parse_codes(body.get("error_codes")),
        "display_id": (str(body["display_id"]).strip() if body.get("display_id") else None),
        "uncertainty": (
            str(body["uncertainty"]).strip() if body.get("uncertainty") else None
        ),
    }


def _insert_revision_graph(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor_id: UUID,
    article_id: UUID,
    cleaned: dict[str, Any],
) -> UUID:
    revision_id = uuid4()
    next_row = connection.execute(
        text(
            """
            SELECT COALESCE(MAX(revision), 0) + 1 AS next_revision
            FROM knowledge.revisions
            WHERE tenant_id = :tenant_id AND article_id = :article_id
            """
        ),
        {"tenant_id": tenant_id, "article_id": article_id},
    ).fetchone()
    revision_number = int(next_row.next_revision) if next_row is not None else 1
    embedding = embed_text(
        cleaned["title"],
        cleaned["symptoms"],
        cleaned["keywords"],
        cleaned["diagnostic_procedure"],
    )
    connection.execute(
        text(
            """
            INSERT INTO knowledge.revisions (
                id, tenant_id, article_id, revision, title, symptoms, keywords,
                platform, version, impact, hypotheses, confirmed_cause,
                prerequisites, diagnostic_procedure, proposed_resolution,
                artifact_revision, risks, rollback_applicability,
                validation_criteria, evidence_references, author_model_provenance,
                reviewer, review_date, expiry, visibility,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :article_id, :revision, :title, :symptoms, :keywords,
                :platform, :version, :impact, CAST(:hypotheses AS jsonb),
                :confirmed_cause, :prerequisites, :diagnostic_procedure,
                :proposed_resolution, :artifact_revision, :risks,
                :rollback_applicability, :validation_criteria,
                CAST(:evidence_references AS jsonb), :author_model_provenance,
                :reviewer, NULL, :expiry, :visibility,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": revision_id,
            "tenant_id": tenant_id,
            "article_id": article_id,
            "revision": revision_number,
            "title": cleaned["title"],
            "symptoms": cleaned["symptoms"],
            "keywords": cleaned["keywords"],
            "platform": cleaned["platform"],
            "version": cleaned["version"],
            "impact": cleaned["impact"],
            "hypotheses": _dump(cleaned["hypotheses"]),
            "confirmed_cause": cleaned["confirmed_cause"],
            "prerequisites": cleaned["prerequisites"],
            "diagnostic_procedure": cleaned["diagnostic_procedure"],
            "proposed_resolution": cleaned["proposed_resolution"],
            "artifact_revision": cleaned["artifact_revision"],
            "risks": cleaned["risks"],
            "rollback_applicability": cleaned["rollback_applicability"],
            "validation_criteria": cleaned["validation_criteria"],
            "evidence_references": _dump(cleaned["evidence_references"]),
            "author_model_provenance": cleaned["author_model_provenance"],
            "reviewer": cleaned["reviewer"],
            "expiry": cleaned["expiry"],
            "visibility": cleaned["visibility"],
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO knowledge.embeddings (
                id, tenant_id, revision_id, model_id, dim, embedding,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :revision_id, :model_id, :dim,
                CAST(:embedding AS vector),
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "revision_id": revision_id,
            "model_id": EMBEDDING_MODEL_ID,
            "dim": EMBEDDING_DIM,
            "embedding": vector_literal(embedding),
            "actor_id": actor_id,
        },
    )
    for code in cleaned["error_codes"]:
        connection.execute(
            text(
                """
                INSERT INTO knowledge.error_codes (
                    tenant_id, revision_id, code, created_at, created_by
                )
                VALUES (:tenant_id, :revision_id, :code, now(), :actor_id)
                """
            ),
            {
                "tenant_id": tenant_id,
                "revision_id": revision_id,
                "code": code,
                "actor_id": actor_id,
            },
        )
    connection.execute(
        text(
            """
            UPDATE knowledge.articles
            SET current_revision_id = :revision_id,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = CASE
                    WHEN :revision > 1 THEN record_version + 1
                    ELSE record_version
                END
            WHERE tenant_id = :tenant_id AND id = :article_id
            """
        ),
        {
            "revision_id": revision_id,
            "revision": revision_number,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "article_id": article_id,
        },
    )
    return revision_id


def create_article(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
    lab_published: bool = False,
) -> dict[str, Any]:
    cleaned = _validate_body(body)
    if lab_published:
        cleaned["lifecycle"] = "published"
    else:
        cleaned["lifecycle"] = "draft"
    actor_id = _actor_id(connection, actor)
    article_id = body.get("id")
    try:
        article_uuid = UUID(str(article_id)) if article_id else uuid4()
    except (ValueError, TypeError) as exc:
        raise KnowledgeValidationError("id must be a UUID") from exc
    display_id = cleaned["display_id"] or _next_id(connection, tenant_id)
    verified_at = datetime.now(UTC) if cleaned["lifecycle"] == "published" else None
    connection.execute(
        text(
            """
            INSERT INTO knowledge.articles (
                id, tenant_id, display_id, lifecycle, visibility,
                current_revision_id, expiry, last_verified_at, uncertainty,
                known_error_problem_id,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :lifecycle, :visibility,
                NULL, :expiry, :last_verified_at, :uncertainty,
                :known_error_problem_id,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": article_uuid,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "lifecycle": cleaned["lifecycle"],
            "visibility": cleaned["visibility"],
            "expiry": cleaned["expiry"],
            "last_verified_at": verified_at,
            "uncertainty": cleaned.get("uncertainty"),
            "known_error_problem_id": cleaned["known_error_problem_id"],
            "actor_id": actor_id,
        },
    )
    _insert_revision_graph(
        connection,
        tenant_id=tenant_id,
        actor_id=actor_id,
        article_id=article_uuid,
        cleaned=cleaned,
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO knowledge.idempotency_keys (
                    tenant_id, key, article_id, created_at
                )
                VALUES (:tenant_id, :key, :article_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "article_id": article_uuid,
            },
        )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="knowledge.article_created",
        resource_type="knowledge.articles",
        resource_id=str(article_uuid),
        correlation_id=correlation_id,
        summary=f"Created {display_id} lifecycle={cleaned['lifecycle']}",
        created_by=actor_id,
    )
    created = get_article(connection, tenant_id, article_uuid)
    assert created is not None
    return created


def search_articles(
    connection: Connection,
    tenant_id: UUID,
    *,
    query: str,
    error_codes: list[str],
    platform: str | None,
    version: str | None,
) -> list[dict[str, Any]]:
    query_text = query.strip()
    if not query_text and not error_codes:
        raise KnowledgeValidationError("query or error_codes is required")
    qvec = vector_literal(embed_text(query_text, " ".join(error_codes)))
    fts_query = query_text or " ".join(error_codes)
    rows = connection.execute(
        text(
            """
            SELECT a.id, a.tenant_id, a.display_id, a.lifecycle, a.visibility,
                   a.current_revision_id, a.expiry, a.last_verified_at,
                   r.id AS revision_id, r.title, r.symptoms, r.keywords,
                   r.platform, r.version,
                   ts_rank_cd(r.search_tsv, plainto_tsquery('english', :fts)) AS fts_rank,
                   (e.embedding <=> CAST(:qvec AS vector)) AS cosine_dist
            FROM knowledge.articles a
            JOIN knowledge.revisions r
              ON r.tenant_id = a.tenant_id AND r.id = a.current_revision_id
            JOIN knowledge.embeddings e
              ON e.tenant_id = r.tenant_id AND e.revision_id = r.id
            WHERE a.tenant_id = :tenant_id
              AND a.lifecycle = 'published'
              AND (a.expiry IS NULL OR a.expiry > now())
              AND (r.expiry IS NULL OR r.expiry > now())
            """
        ),
        {"tenant_id": tenant_id, "fts": fts_query, "qvec": qvec},
    ).fetchall()
    hits: list[dict[str, Any]] = []
    now = datetime.now(UTC)
    for row in rows:
        if not environment_compatible(
            article_platform=row.platform,
            article_version=row.version,
            query_platform=platform,
            query_version=version,
        ):
            continue
        codes = _error_codes(connection, tenant_id, row.revision_id)
        scored = hybrid_score(
            semantic=cosine_similarity(float(row.cosine_dist or 1.0)),
            keywords=min(1.0, float(row.fts_rank or 0.0) * 10.0),
            environment=environment_score(
                article_platform=row.platform,
                article_version=row.version,
                query_platform=platform,
                query_version=version,
            ),
            freshness=freshness_score(_as_utc(row.last_verified_at), now=now),
            exact_error=exact_error_hit(codes, error_codes),
            historical=HISTORICAL_SUCCESS_DEFAULT,
        )
        hits.append(
            {
                "id": str(row.id),
                "display_id": row.display_id,
                "tenant_id": str(row.tenant_id),
                "revision_id": str(row.revision_id),
                "title": row.title,
                "symptoms": row.symptoms,
                "keywords": row.keywords,
                "error_codes": codes,
                "platform": row.platform,
                "version": row.version,
                "lifecycle": row.lifecycle,
                "expired": False,
                "score": scored["score"],
                "score_breakdown": scored["breakdown"],
            }
        )
    hits.sort(key=lambda item: (-item["score"], item["display_id"]))
    return hits
