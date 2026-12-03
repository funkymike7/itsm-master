"""Append-only G8 decisions. Tamper writes invalidations; never UPDATE."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.approval.types import (
    ACTION_AUTHORIZE,
    ACTION_DENY,
    CHANGE_OK,
    DENIED,
    DIGEST_RE,
    GRANTED,
    INVALIDATED,
    MAX_TTL_SECONDS,
    REASON_ARTIFACT,
    REASON_CHANGE,
    REASON_ENVIRONMENT,
    REASON_PARAMETER,
    REASON_POLICY,
    REASON_TARGET,
    ApprovalExpiredError,
    ApprovalValidationError,
    AuditUnavailableError,
    IdentityUnavailableError,
    RejectedSolutionError,
    SelfApprovalError,
)
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue

_DECISION_SELECT = """
    SELECT d.id, d.tenant_id, d.display_id, d.action, d.package_id, d.revision_id,
           d.artifact_sha256, d.parameter_digest, d.target_id, d.environment,
           d.policy_id, d.policy_version, d.change_id, d.solution_id, d.article_id,
           d.author_subject, d.reviewer_subject, d.reviewer_id, d.expires_at,
           d.created_at, d.updated_at, d.record_version
    FROM approval.decisions d
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _subject_for_id(connection: Connection, tenant_id: UUID, user_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            SELECT subject FROM identity.users
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": user_id},
    ).fetchone()
    if row is not None:
        return str(row.subject)
    if user_id == PLATFORM_ACTOR_ID:
        return "platform.seed"
    return str(user_id)


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _next_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO approval.decision_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = approval.decision_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"APR-{int(row.last_value):07d}"


def _audit_or_unavailable(**kwargs: Any) -> None:
    try:
        record_event(**kwargs)
    except (AuditWriteError, OutboxWriteError) as exc:
        raise AuditUnavailableError("audit insert failed") from exc


def _parse_expiry(raw: Any) -> datetime:
    if raw in (None, ""):
        raise ApprovalExpiredError("expires_at is required")
    text_value = str(raw).strip()
    try:
        parsed = datetime.fromisoformat(text_value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ApprovalExpiredError("expires_at must be ISO-8601") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    now = datetime.now(UTC)
    if parsed <= now:
        raise ApprovalExpiredError("expires_at is already in the past")
    if parsed > now + timedelta(seconds=MAX_TTL_SECONDS):
        raise ApprovalExpiredError("expires_at exceeds the lab authorization TTL")
    return parsed.astimezone(UTC)


def _digest(name: str, raw: Any) -> str:
    value = str(raw or "").strip().lower()
    if not DIGEST_RE.match(value):
        raise ApprovalValidationError(f"{name} must be a SHA-256 hex digest")
    return value


def list_invalidations(
    connection: Connection, tenant_id: UUID, decision_id: UUID
) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT id, reason, observed, created_at
            FROM approval.invalidations
            WHERE tenant_id = :tenant_id AND decision_id = :decision_id
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"tenant_id": tenant_id, "decision_id": decision_id},
    ).fetchall()
    return [
        {
            "id": str(row.id),
            "reason": row.reason,
            "observed": (
                row.observed
                if isinstance(row.observed, dict)
                else json.loads(row.observed or "{}")
            ),
            "created_at": _iso(row.created_at),
        }
        for row in rows
    ]


def decision_payload(
    row: Any,
    *,
    invalidations: list[dict[str, Any]] | None = None,
    live_artifact_sha256: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    current = now or datetime.now(UTC)
    expires = row.expires_at
    if expires is not None and expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    expired = bool(expires is not None and expires <= current)
    notes = invalidations or []
    status = "valid"
    if row.action != ACTION_AUTHORIZE:
        status = "denied"
    elif notes:
        status = "invalidated"
    elif expired:
        status = "expired"
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "action": row.action,
        "package_id": str(row.package_id),
        "revision_id": str(row.revision_id) if row.revision_id else None,
        "artifact_sha256": row.artifact_sha256,
        "parameter_digest": row.parameter_digest,
        "target_id": row.target_id,
        "environment": row.environment,
        "policy_id": str(row.policy_id) if row.policy_id else None,
        "policy_version": int(row.policy_version),
        "change_id": str(row.change_id) if row.change_id else None,
        "solution_id": str(row.solution_id) if row.solution_id else None,
        "article_id": str(row.article_id) if row.article_id else None,
        "author_subject": row.author_subject,
        "reviewer_subject": row.reviewer_subject,
        "expires_at": _iso(row.expires_at),
        "live_artifact_sha256": live_artifact_sha256,
        "invalidations": notes,
        "status": status,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_decision(
    connection: Connection, tenant_id: UUID, decision_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_DECISION_SELECT + " WHERE d.tenant_id = :tenant_id AND d.id = :id"),
        {"tenant_id": tenant_id, "id": decision_id},
    ).fetchone()
    if row is None:
        return None
    return decision_payload(
        row, invalidations=list_invalidations(connection, tenant_id, decision_id)
    )


def list_decisions(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[dict[str, Any]]:
    clauses = ["d.tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("d.id > :after")
        params["after"] = after
    sql = (
        _DECISION_SELECT
        + " WHERE "
        + " AND ".join(clauses)
        + " ORDER BY d.id ASC LIMIT :limit"
    )
    rows = connection.execute(text(sql), params).fetchall()
    return [
        decision_payload(
            row, invalidations=list_invalidations(connection, tenant_id, row.id)
        )
        for row in rows
    ]


def find_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT decision_id FROM approval.decision_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_decision(connection, tenant_id, row.decision_id)


def _load_package(
    connection: Connection,
    tenant_id: UUID,
    package_id: UUID,
    revision_id: UUID | None,
) -> Any:
    if revision_id is None:
        sql = """
            SELECT p.id, p.created_by, p.current_revision_id, r.id AS revision_id,
                   r.digest_sha256, r.risk
            FROM automation.packages p
            JOIN automation.revisions r
              ON r.tenant_id = p.tenant_id AND r.id = p.current_revision_id
            WHERE p.tenant_id = :tenant_id AND p.id = :id
        """
        params: dict[str, Any] = {"tenant_id": tenant_id, "id": package_id}
    else:
        sql = """
            SELECT p.id, p.created_by, p.current_revision_id, r.id AS revision_id,
                   r.digest_sha256, r.risk
            FROM automation.packages p
            JOIN automation.revisions r
              ON r.tenant_id = p.tenant_id AND r.package_id = p.id
            WHERE p.tenant_id = :tenant_id AND p.id = :id AND r.id = :revision_id
        """
        params = {
            "tenant_id": tenant_id,
            "id": package_id,
            "revision_id": revision_id,
        }
    row = connection.execute(text(sql), params).fetchone()
    if row is None:
        raise ApprovalValidationError("package or revision was not found")
    return row


def _require_policy(
    connection: Connection, tenant_id: UUID, policy_id: UUID | None, version: int
) -> UUID:
    if policy_id is None:
        row = connection.execute(
            text(
                """
                SELECT p.id FROM approval.policies p
                JOIN approval.policy_revisions r
                  ON r.tenant_id = p.tenant_id AND r.policy_id = p.id
                WHERE p.tenant_id = :tenant_id AND p.policy_key = 'lab.execution'
                  AND r.revision = :revision
                """
            ),
            {"tenant_id": tenant_id, "revision": version},
        ).fetchone()
    else:
        row = connection.execute(
            text(
                """
                SELECT p.id FROM approval.policies p
                JOIN approval.policy_revisions r
                  ON r.tenant_id = p.tenant_id AND r.policy_id = p.id
                WHERE p.tenant_id = :tenant_id AND p.id = :id
                  AND r.revision = :revision
                """
            ),
            {"tenant_id": tenant_id, "id": policy_id, "revision": version},
        ).fetchone()
    if row is None:
        raise ApprovalValidationError("pinned policy version does not exist")
    return row.id


def _require_change(
    connection: Connection, tenant_id: UUID, change_id: UUID, *, required: bool
) -> None:
    row = connection.execute(
        text(
            """
            SELECT state, change_type, change_model
            FROM change.changes
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": change_id},
    ).fetchone()
    if row is None:
        raise ApprovalValidationError("change was not found")
    if required and row.state not in CHANGE_OK:
        raise ApprovalValidationError("G7 change is not authorized")
    if row.state not in CHANGE_OK:
        raise ApprovalValidationError("G7 change is not authorized")


def _reject_if_solution(
    connection: Connection, tenant_id: UUID, solution_id: UUID
) -> None:
    row = connection.execute(
        text(
            """
            SELECT state FROM knowledge.solutions
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": solution_id},
    ).fetchone()
    if row is None:
        raise ApprovalValidationError("solution was not found")
    if row.state == "rejected":
        raise RejectedSolutionError("rejected solutions cannot be authorized")


def _reject_if_expired_article(
    connection: Connection, tenant_id: UUID, article_id: UUID
) -> None:
    row = connection.execute(
        text(
            """
            SELECT a.expiry AS article_expiry, r.expiry AS revision_expiry
            FROM knowledge.articles a
            JOIN knowledge.revisions r
              ON r.tenant_id = a.tenant_id AND r.id = a.current_revision_id
            WHERE a.tenant_id = :tenant_id AND a.id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": article_id},
    ).fetchone()
    if row is None:
        raise ApprovalValidationError("article was not found")
    expiry = row.article_expiry or row.revision_expiry
    if expiry is None:
        return
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=UTC)
    if expiry <= datetime.now(UTC):
        raise ApprovalValidationError("expired knowledge cannot be the sole G1 evidence")


def mismatch_reasons(
    *,
    bound: dict[str, Any],
    observed: dict[str, Any],
) -> list[tuple[str, Any]]:
    reasons: list[tuple[str, Any]] = []
    artifact = str(observed.get("artifact_sha256") or "").strip().lower()
    if artifact and artifact != str(bound.get("artifact_sha256") or "").lower():
        reasons.append((REASON_ARTIFACT, artifact))
    parameter = str(observed.get("parameter_digest") or "").strip().lower()
    if parameter and parameter != str(bound.get("parameter_digest") or "").lower():
        reasons.append((REASON_PARAMETER, parameter))
    target = str(observed.get("target_id") or "").strip()
    if target and target != str(bound.get("target_id") or ""):
        reasons.append((REASON_TARGET, target))
    environment = str(observed.get("environment") or "").strip()
    if environment and environment != str(bound.get("environment") or ""):
        reasons.append((REASON_ENVIRONMENT, environment))
    policy_version = observed.get("policy_version")
    if policy_version not in (None, "") and int(policy_version) != int(
        bound.get("policy_version") or 0
    ):
        reasons.append((REASON_POLICY, int(policy_version)))
    change_id = observed.get("change_id")
    bound_change = bound.get("change_id")
    if change_id not in (None, "") and str(change_id) != str(bound_change or ""):
        reasons.append((REASON_CHANGE, str(change_id)))
    return reasons


def _insert_invalidation(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor_id: UUID,
    decision_id: UUID,
    reason: str,
    observed: dict[str, Any],
    correlation_id: UUID | None,
    actor: str,
) -> None:
    existing = connection.execute(
        text(
            """
            SELECT id FROM approval.invalidations
            WHERE tenant_id = :tenant_id AND decision_id = :decision_id
              AND reason = :reason
            LIMIT 1
            """
        ),
        {
            "tenant_id": tenant_id,
            "decision_id": decision_id,
            "reason": reason,
        },
    ).fetchone()
    if existing is not None:
        return
    connection.execute(
        text(
            """
            INSERT INTO approval.invalidations (
                id, tenant_id, decision_id, reason, observed,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :decision_id, :reason, CAST(:observed AS jsonb),
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "decision_id": decision_id,
            "reason": reason,
            "observed": json.dumps(observed),
            "actor_id": actor_id,
        },
    )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="approval.invalidated",
        resource_type="approval.decisions",
        resource_id=str(decision_id),
        correlation_id=correlation_id,
        summary=f"invalidated reason={reason}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=INVALIDATED,
            aggregate_id=decision_id,
            correlation_id=correlation_id,
            payload={"reason": reason},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc


def _live_artifact(
    connection: Connection, tenant_id: UUID, package_id: UUID
) -> str | None:
    row = connection.execute(
        text(
            """
            SELECT r.digest_sha256
            FROM automation.packages p
            JOIN automation.revisions r
              ON r.tenant_id = p.tenant_id AND r.id = p.current_revision_id
            WHERE p.tenant_id = :tenant_id AND p.id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": package_id},
    ).fetchone()
    return str(row.digest_sha256) if row is not None else None


def refresh_decision(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    decision_id: UUID,
    observed: dict[str, Any] | None = None,
    correlation_id: UUID | None = None,
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_DECISION_SELECT + " WHERE d.tenant_id = :tenant_id AND d.id = :id"),
        {"tenant_id": tenant_id, "id": decision_id},
    ).fetchone()
    if row is None:
        return None
    actor_id = _actor_id(connection, actor)
    live = _live_artifact(connection, tenant_id, row.package_id)
    bound = {
        "artifact_sha256": row.artifact_sha256,
        "parameter_digest": row.parameter_digest,
        "target_id": row.target_id,
        "environment": row.environment,
        "policy_version": row.policy_version,
        "change_id": str(row.change_id) if row.change_id else None,
    }
    probe = dict(observed or {})
    if live:
        probe.setdefault("artifact_sha256", live)
    for reason, value in mismatch_reasons(bound=bound, observed=probe):
        _insert_invalidation(
            connection,
            tenant_id=tenant_id,
            actor_id=actor_id,
            decision_id=decision_id,
            reason=reason,
            observed={"field": reason, "value": value},
            correlation_id=correlation_id,
            actor=actor,
        )
    refreshed = connection.execute(
        text(_DECISION_SELECT + " WHERE d.tenant_id = :tenant_id AND d.id = :id"),
        {"tenant_id": tenant_id, "id": decision_id},
    ).fetchone()
    assert refreshed is not None
    return decision_payload(
        refreshed,
        invalidations=list_invalidations(connection, tenant_id, decision_id),
        live_artifact_sha256=live,
    )


def create_decision(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    if not (actor or "").strip():
        raise IdentityUnavailableError("identity context is missing")
    action = str(body.get("action") or "").strip()
    if action == "approve_documentation":
        raise ApprovalValidationError(
            "approve_documentation does not create execution authorization"
        )
    if action not in {ACTION_AUTHORIZE, ACTION_DENY}:
        raise ApprovalValidationError("action must be authorize_execution")
    def _uuid(raw: Any, name: str, *, required: bool = False) -> UUID | None:
        if raw in (None, ""):
            if required:
                raise ApprovalValidationError(f"{name} is required")
            return None
        try:
            return UUID(str(raw))
        except (ValueError, TypeError) as exc:
            raise ApprovalValidationError(f"{name} must be a UUID") from exc

    package_id = _uuid(body.get("package_id"), "package_id", required=True)
    assert package_id is not None
    revision_id = _uuid(body.get("revision_id"), "revision_id")
    package = _load_package(connection, tenant_id, package_id, revision_id)
    artifact = _digest(
        "artifact_sha256",
        body.get("artifact_sha256") or body.get("artifact_digest"),
    )
    if artifact != str(package.digest_sha256).lower():
        raise ApprovalValidationError("artifact_sha256 does not match the package revision")
    parameter = _digest("parameter_digest", body.get("parameter_digest"))
    target_id = str(body.get("target_id") or "").strip()
    if not target_id:
        raise ApprovalValidationError("target_id is required")
    environment = str(body.get("environment") or "lab").strip()
    if environment != "lab":
        raise ApprovalValidationError("environment must be lab")
    try:
        policy_version = int(body.get("policy_version"))
    except (TypeError, ValueError) as exc:
        raise ApprovalValidationError("policy_version is required") from exc
    policy_id = _uuid(body.get("policy_id"), "policy_id")
    bound_policy_id = _require_policy(connection, tenant_id, policy_id, policy_version)
    change_id = _uuid(body.get("change_id"), "change_id")
    risk = str(package.risk or "")
    if risk == "R1" and change_id is None:
        raise ApprovalValidationError("R1 requires a change_id (G7)")
    if change_id is not None:
        _require_change(connection, tenant_id, change_id, required=risk == "R1")
    solution_id = _uuid(body.get("solution_id"), "solution_id")
    if solution_id is not None:
        _reject_if_solution(connection, tenant_id, solution_id)
    article_id = _uuid(body.get("article_id"), "article_id")
    if article_id is not None:
        _reject_if_expired_article(connection, tenant_id, article_id)
    expires_at = _parse_expiry(body.get("expires_at"))
    reviewer_id = _actor_id(connection, actor)
    author_subject = _subject_for_id(connection, tenant_id, package.created_by)
    if actor == author_subject or reviewer_id == package.created_by:
        raise SelfApprovalError("author cannot approve their own package")
    if action == ACTION_DENY:
        event_type = DENIED
        audit_action = "approval.denied"
    else:
        event_type = GRANTED
        audit_action = "approval.granted"
    decision_id = uuid4()
    display_id = _next_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO approval.decisions (
                id, tenant_id, display_id, action, package_id, revision_id,
                artifact_sha256, parameter_digest, target_id, environment,
                policy_id, policy_version, change_id, solution_id, article_id,
                author_subject, reviewer_subject, reviewer_id, expires_at,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :action, :package_id, :revision_id,
                :artifact_sha256, :parameter_digest, :target_id, :environment,
                :policy_id, :policy_version, :change_id, :solution_id, :article_id,
                :author_subject, :reviewer_subject, :reviewer_id, :expires_at,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": decision_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "action": action,
            "package_id": package_id,
            "revision_id": package.revision_id,
            "artifact_sha256": artifact,
            "parameter_digest": parameter,
            "target_id": target_id,
            "environment": environment,
            "policy_id": bound_policy_id,
            "policy_version": policy_version,
            "change_id": change_id,
            "solution_id": solution_id,
            "article_id": article_id,
            "author_subject": author_subject,
            "reviewer_subject": actor,
            "reviewer_id": reviewer_id,
            "expires_at": expires_at,
            "actor_id": reviewer_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO approval.decision_idempotency_keys (
                    tenant_id, key, decision_id, created_at
                )
                VALUES (:tenant_id, :key, :decision_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "decision_id": decision_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action=audit_action,
        resource_type="approval.decisions",
        resource_id=str(decision_id),
        correlation_id=correlation_id,
        summary=f"{action} {display_id}",
        created_by=reviewer_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_id=decision_id,
            correlation_id=correlation_id,
            payload={"display_id": display_id, "action": action},
            created_by=reviewer_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    created = get_decision(connection, tenant_id, decision_id)
    assert created is not None
    return created
