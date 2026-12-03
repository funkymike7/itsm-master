"""Policy writes share a transaction with audit. Revisions are immutable."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue
from itsm_api.modules.policy.evaluate import evaluate_document
from itsm_api.modules.policy.types import (
    LAB_POLICY_KEY,
    POLICY_PUBLISHED,
    AuditUnavailableError,
    EvaluationInput,
    EvaluationResult,
    IdentityUnavailableError,
    PolicyDocument,
    PolicyUnavailableError,
    PolicyValidationError,
    digest_policy,
    load_lab_policy_document,
)

_POLICY_SELECT = """
    SELECT p.id, p.tenant_id, p.display_id, p.policy_key, p.lifecycle,
           p.current_revision_id, p.created_at, p.updated_at, p.record_version,
           r.revision, r.digest_sha256, r.document
    FROM approval.policies p
    LEFT JOIN approval.policy_revisions r
      ON r.tenant_id = p.tenant_id AND r.id = p.current_revision_id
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
            INSERT INTO approval.policy_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = approval.policy_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"POL-{int(row.last_value):07d}"


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _load(value: Any) -> Any:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


def policy_payload(row: Any) -> dict[str, Any]:
    document = _load(row.document)
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "policy_key": row.policy_key,
        "lifecycle": row.lifecycle,
        "current_revision_id": (
            str(row.current_revision_id) if row.current_revision_id else None
        ),
        "revision": int(row.revision) if getattr(row, "revision", None) is not None else None,
        "digest_sha256": row.digest_sha256,
        "document": document,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_policy(
    connection: Connection, tenant_id: UUID, policy_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_POLICY_SELECT + " WHERE p.tenant_id = :tenant_id AND p.id = :id"),
        {"tenant_id": tenant_id, "id": policy_id},
    ).fetchone()
    return policy_payload(row) if row else None


def list_policies(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[dict[str, Any]]:
    clauses = ["p.tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("p.id > :after")
        params["after"] = after
    sql = (
        _POLICY_SELECT
        + " WHERE "
        + " AND ".join(clauses)
        + " ORDER BY p.id ASC LIMIT :limit"
    )
    rows = connection.execute(text(sql), params).fetchall()
    return [policy_payload(row) for row in rows]


def find_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT policy_id FROM approval.idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_policy(connection, tenant_id, row.policy_id)


def _validate_publish(body: dict[str, Any]) -> dict[str, Any]:
    if isinstance(body.get("document"), dict):
        raw = dict(body["document"])
    else:
        allowed = set(PolicyDocument.model_fields)
        raw = {key: value for key, value in body.items() if key in allowed}
    key = str(body.get("policy_key") or raw.get("id") or "").strip()
    if key:
        raw["id"] = key
    try:
        document = PolicyDocument.model_validate(raw).model_dump()
    except Exception as exc:
        raise PolicyValidationError("policy document is invalid") from exc
    if "lab" not in document["allowed_environments"]:
        raise PolicyValidationError("allowed_environments must include lab")
    if any(env != "lab" for env in document["allowed_environments"]):
        raise PolicyValidationError("only lab is an allowed environment in this phase")
    digest = digest_policy(document)
    supplied = body.get("digest") or body.get("digest_sha256")
    if supplied not in (None, "") and str(supplied).strip().lower() != digest:
        raise PolicyValidationError("digest does not match canonical SHA-256")
    display_id = str(body["display_id"]).strip() if body.get("display_id") else None
    return {
        "document": document,
        "digest_sha256": digest,
        "policy_key": document["id"],
        "display_id": display_id,
    }


def _insert_revision(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor_id: UUID,
    policy_id: UUID,
    cleaned: dict[str, Any],
    revision_id: UUID | None = None,
) -> UUID:
    next_row = connection.execute(
        text(
            """
            SELECT COALESCE(MAX(revision), 0) + 1 AS next_revision
            FROM approval.policy_revisions
            WHERE tenant_id = :tenant_id AND policy_id = :policy_id
            """
        ),
        {"tenant_id": tenant_id, "policy_id": policy_id},
    ).fetchone()
    revision_number = int(next_row.next_revision) if next_row is not None else 1
    rid = revision_id or uuid4()
    connection.execute(
        text(
            """
            INSERT INTO approval.policy_revisions (
                id, tenant_id, policy_id, revision, digest_sha256, document,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :policy_id, :revision, :digest_sha256,
                CAST(:document AS jsonb),
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": rid,
            "tenant_id": tenant_id,
            "policy_id": policy_id,
            "revision": revision_number,
            "digest_sha256": cleaned["digest_sha256"],
            "document": json.dumps(cleaned["document"]),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            UPDATE approval.policies
            SET current_revision_id = :revision_id,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = CASE
                    WHEN :revision > 1 THEN record_version + 1
                    ELSE record_version
                END
            WHERE tenant_id = :tenant_id AND id = :policy_id
            """
        ),
        {
            "revision_id": rid,
            "revision": revision_number,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "policy_id": policy_id,
        },
    )
    return rid


def _audit_or_unavailable(**kwargs: Any) -> None:
    try:
        record_event(**kwargs)
    except (AuditWriteError, OutboxWriteError) as exc:
        raise AuditUnavailableError("audit insert failed") from exc


def create_policy(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
    policy_id: UUID | None = None,
    revision_id: UUID | None = None,
) -> dict[str, Any]:
    if not (actor or "").strip():
        raise IdentityUnavailableError("identity context is missing")
    cleaned = _validate_publish(body)
    actor_id = _actor_id(connection, actor)
    raw_id = body.get("id")
    try:
        policy_uuid = policy_id or (UUID(str(raw_id)) if raw_id else uuid4())
    except (ValueError, TypeError) as exc:
        raise PolicyValidationError("id must be a UUID") from exc
    display_id = cleaned["display_id"] or _next_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO approval.policies (
                id, tenant_id, display_id, policy_key, lifecycle,
                current_revision_id,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :policy_key, 'published',
                NULL,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": policy_uuid,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "policy_key": cleaned["policy_key"],
            "actor_id": actor_id,
        },
    )
    _insert_revision(
        connection,
        tenant_id=tenant_id,
        actor_id=actor_id,
        policy_id=policy_uuid,
        cleaned=cleaned,
        revision_id=revision_id,
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO approval.idempotency_keys (
                    tenant_id, key, policy_id, created_at
                )
                VALUES (:tenant_id, :key, :policy_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "policy_id": policy_uuid,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="policy.published",
        resource_type="approval.policies",
        resource_id=str(policy_uuid),
        correlation_id=correlation_id,
        summary=f"Published {display_id} digest={cleaned['digest_sha256'][:12]}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=POLICY_PUBLISHED,
            aggregate_id=policy_uuid,
            correlation_id=correlation_id,
            payload={
                "display_id": display_id,
                "digest_sha256": cleaned["digest_sha256"],
            },
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    created = get_policy(connection, tenant_id, policy_uuid)
    assert created is not None
    return created


def create_revision(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    policy_id: UUID,
    body: dict[str, Any],
    correlation_id: UUID | None,
    idempotency_key: str | None = None,
) -> dict[str, Any] | None:
    if not (actor or "").strip():
        raise IdentityUnavailableError("identity context is missing")
    existing = connection.execute(
        text(
            "SELECT id, policy_key FROM approval.policies "
            "WHERE tenant_id = :tenant_id AND id = :id"
        ),
        {"tenant_id": tenant_id, "id": policy_id},
    ).fetchone()
    if existing is None:
        return None
    payload = dict(body)
    payload.setdefault("policy_key", existing.policy_key)
    cleaned = _validate_publish(payload)
    if cleaned["policy_key"] != existing.policy_key:
        raise PolicyValidationError("policy_key cannot change across revisions")
    actor_id = _actor_id(connection, actor)
    _insert_revision(
        connection,
        tenant_id=tenant_id,
        actor_id=actor_id,
        policy_id=policy_id,
        cleaned=cleaned,
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO approval.idempotency_keys (
                    tenant_id, key, policy_id, created_at
                )
                VALUES (:tenant_id, :key, :policy_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "policy_id": policy_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="policy.published",
        resource_type="approval.policy_revisions",
        resource_id=str(policy_id),
        correlation_id=correlation_id,
        summary=f"Revised {existing.policy_key} digest={cleaned['digest_sha256'][:12]}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=POLICY_PUBLISHED,
            aggregate_id=policy_id,
            correlation_id=correlation_id,
            payload={"digest_sha256": cleaned["digest_sha256"]},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    return get_policy(connection, tenant_id, policy_id)


_PINNED_SELECT = """
    SELECT p.id, p.tenant_id, p.display_id, p.policy_key, p.lifecycle,
           r.id AS current_revision_id, p.created_at, p.updated_at,
           p.record_version, r.revision, r.digest_sha256, r.document
    FROM approval.policies p
    JOIN approval.policy_revisions r
      ON r.tenant_id = p.tenant_id AND r.policy_id = p.id
"""


def _load_bound_revision(
    connection: Connection,
    tenant_id: UUID,
    *,
    policy_id: UUID | None,
    policy_version: int | None,
) -> Any:
    params: dict[str, Any] = {"tenant_id": tenant_id}
    if policy_id is not None:
        params["id"] = policy_id
        identity = "p.id = :id"
    else:
        params["key"] = LAB_POLICY_KEY
        identity = "p.policy_key = :key"
    if policy_version is None:
        return connection.execute(
            text(_POLICY_SELECT + " WHERE p.tenant_id = :tenant_id AND " + identity),
            params,
        ).fetchone()
    params["revision"] = policy_version
    return connection.execute(
        text(
            _PINNED_SELECT
            + " WHERE p.tenant_id = :tenant_id AND "
            + identity
            + " AND r.revision = :revision"
        ),
        params,
    ).fetchone()


def evaluate_policy(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    correlation_id: UUID | None,
) -> EvaluationResult:
    if not (actor or "").strip():
        raise IdentityUnavailableError("identity context is missing")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    policy_id_raw = payload.get("policy_id")
    policy_id: UUID | None
    if policy_id_raw in (None, ""):
        policy_id = None
    else:
        try:
            policy_id = UUID(str(policy_id_raw))
        except (ValueError, TypeError) as exc:
            raise PolicyValidationError("policy_id must be a UUID") from exc
    inp = EvaluationInput.model_validate({**payload, "actor": actor})
    row = _load_bound_revision(
        connection,
        tenant_id,
        policy_id=policy_id,
        policy_version=inp.policy_version,
    )
    if row is None or row.document is None:
        raise PolicyUnavailableError("no bound policy revision for this tenant")
    document = PolicyDocument.model_validate(_load(row.document))
    result = evaluate_document(
        document,
        inp,
        policy_version=int(row.revision),
        policy_digest=row.digest_sha256,
    )
    actor_id = _actor_id(connection, actor)
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="policy.evaluated",
        resource_type="approval.policies",
        resource_id=str(row.id),
        correlation_id=correlation_id,
        summary=f"decision={result.decision}",
        created_by=actor_id,
    )
    return result


def seed_lab_policies(
    connection: Connection,
    *,
    tenant_id: UUID,
    policy_id: UUID,
    revision_id: UUID,
    display_id: str,
) -> None:
    if get_policy(connection, tenant_id, policy_id) is not None:
        return
    body = load_lab_policy_document()
    body["id"] = str(policy_id)
    body["display_id"] = display_id
    body["policy_key"] = LAB_POLICY_KEY
    body["document"] = load_lab_policy_document()
    create_policy(
        connection,
        tenant_id=tenant_id,
        actor="platform.seed",
        body=body,
        idempotency_key=None,
        correlation_id=None,
        policy_id=policy_id,
        revision_id=revision_id,
    )
