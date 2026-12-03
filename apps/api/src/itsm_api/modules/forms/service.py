"""Immutable catalog form revisions. Payload validation is not execute."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.catalog.service import get_offering
from itsm_api.modules.forms.types import (
    CREATED,
    LIFECYCLES,
    PUBLISHED,
    AuditUnavailableError,
    FormValidationError,
    IdentityUnavailableError,
    InvalidFormError,
    TransitionError,
    assert_subset_schema,
    validate_payload,
)
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue

_SELECT = """
    SELECT id, tenant_id, offering_id, revision, digest_sha256, document, lifecycle,
           created_at, updated_at, record_version
    FROM catalog.form_revisions
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _require_actor(actor: str) -> None:
    if not (actor or "").strip():
        raise IdentityUnavailableError("identity context is missing")


def _audit_or_unavailable(**kwargs: Any) -> None:
    try:
        record_event(**kwargs)
    except (AuditWriteError, OutboxWriteError) as exc:
        raise AuditUnavailableError("audit insert failed") from exc


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _dump(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _load(value: Any) -> Any:
    if value is None:
        return {}
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


def _digest(document: dict[str, Any]) -> str:
    return hashlib.sha256(_dump(document).encode("utf-8")).hexdigest()


def revision_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "offering_id": str(row.offering_id),
        "tenant_id": str(row.tenant_id),
        "revision": int(row.revision),
        "digest_sha256": row.digest_sha256,
        "document": _load(row.document),
        "lifecycle": row.lifecycle,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def find_form_idempotency(connection: Connection, tenant_id: UUID, key: str) -> UUID | None:
    row = connection.execute(
        text(
            """
            SELECT resource_id FROM catalog.form_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    return None if row is None else row.resource_id


def get_revision(
    connection: Connection, tenant_id: UUID, offering_id: UUID, revision: int
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            _SELECT
            + """
            WHERE tenant_id = :tenant_id AND offering_id = :offering_id
              AND revision = :revision
            """
        ),
        {"tenant_id": tenant_id, "offering_id": offering_id, "revision": revision},
    ).fetchone()
    if row is None:
        return None
    return revision_payload(row)


def get_revision_by_id(
    connection: Connection, tenant_id: UUID, revision_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": revision_id},
    ).fetchone()
    if row is None:
        return None
    return revision_payload(row)


def list_revisions(
    connection: Connection, tenant_id: UUID, offering_id: UUID
) -> dict[str, Any] | None:
    offering = get_offering(connection, tenant_id, offering_id)
    if offering is None:
        return None
    rows = connection.execute(
        text(
            _SELECT
            + """
            WHERE tenant_id = :tenant_id AND offering_id = :offering_id
            ORDER BY revision ASC
            """
        ),
        {"tenant_id": tenant_id, "offering_id": offering_id},
    ).fetchall()
    return {
        "offering_id": str(offering_id),
        "data": [revision_payload(row) for row in rows],
    }


def get_published_revision(
    connection: Connection, tenant_id: UUID, offering_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            _SELECT
            + """
            WHERE tenant_id = :tenant_id AND offering_id = :offering_id
              AND lifecycle = 'published'
            """
        ),
        {"tenant_id": tenant_id, "offering_id": offering_id},
    ).fetchone()
    if row is None:
        return None
    return revision_payload(row)


def assert_request_form_values(
    connection: Connection,
    tenant_id: UUID,
    offering_id: UUID,
    form_values: Any,
) -> None:
    published = get_published_revision(connection, tenant_id, offering_id)
    if published is None:
        return
    if form_values is None:
        form_values = {}
    if not isinstance(form_values, dict):
        raise InvalidFormError("form_values must be an object")
    validate_payload(published["document"], form_values)


def _next_revision(connection: Connection, tenant_id: UUID, offering_id: UUID) -> int:
    row = connection.execute(
        text(
            """
            INSERT INTO catalog.form_revision_counters (tenant_id, offering_id, last_value)
            VALUES (:tenant_id, :offering_id, 1)
            ON CONFLICT (tenant_id, offering_id) DO UPDATE
            SET last_value = catalog.form_revision_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id, "offering_id": offering_id},
    ).fetchone()
    assert row is not None
    return int(row.last_value)


def create_revision(
    connection: Connection,
    *,
    tenant_id: UUID,
    offering_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    offering = get_offering(connection, tenant_id, offering_id)
    if offering is None:
        raise LookupError("offering not found")
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    document = payload.get("document")
    if not isinstance(document, dict):
        raise FormValidationError("document is required")
    assert_subset_schema(document)
    actor_id = _actor_id(connection, actor)
    revision_id = uuid4()
    revision = _next_revision(connection, tenant_id, offering_id)
    digest = _digest(document)
    connection.execute(
        text(
            """
            INSERT INTO catalog.form_revisions (
                id, tenant_id, offering_id, revision, digest_sha256, document, lifecycle,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :offering_id, :revision, :digest,
                CAST(:document AS jsonb), 'draft',
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": revision_id,
            "tenant_id": tenant_id,
            "offering_id": offering_id,
            "revision": revision,
            "digest": digest,
            "document": _dump(document),
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO catalog.form_idempotency_keys (
                    tenant_id, key, resource_id, created_at
                )
                VALUES (:tenant_id, :key, :resource_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "resource_id": revision_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="form.revision_created",
        resource_type="catalog.form_revisions",
        resource_id=str(revision_id),
        correlation_id=correlation_id,
        summary=f"offering={offering_id} revision={revision} draft",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=CREATED,
            aggregate_id=revision_id,
            correlation_id=correlation_id,
            payload={"offering_id": str(offering_id), "revision": revision, "lifecycle": "draft"},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_revision_by_id(connection, tenant_id, revision_id)
    assert loaded is not None
    return loaded


def publish_revision(
    connection: Connection,
    *,
    tenant_id: UUID,
    offering_id: UUID,
    revision: int,
    actor: str,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    current = get_revision(connection, tenant_id, offering_id, revision)
    if current is None:
        raise LookupError("form revision not found")
    if current["lifecycle"] not in LIFECYCLES:
        raise TransitionError("unknown form lifecycle")
    if current["lifecycle"] == "published":
        return current
    if current["lifecycle"] != "draft":
        raise TransitionError("only a draft revision can be published")
    assert_subset_schema(current["document"])
    actor_id = _actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE catalog.form_revisions
            SET lifecycle = 'retired',
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND offering_id = :offering_id
              AND lifecycle = 'published'
            """
        ),
        {"tenant_id": tenant_id, "offering_id": offering_id, "actor_id": actor_id},
    )
    connection.execute(
        text(
            """
            UPDATE catalog.form_revisions
            SET lifecycle = 'published',
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND offering_id = :offering_id
              AND revision = :revision AND lifecycle = 'draft'
            """
        ),
        {
            "tenant_id": tenant_id,
            "offering_id": offering_id,
            "revision": revision,
            "actor_id": actor_id,
        },
    )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="form.revision_published",
        resource_type="catalog.form_revisions",
        resource_id=current["id"],
        correlation_id=correlation_id,
        summary=f"offering={offering_id} revision={revision} published",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=PUBLISHED,
            aggregate_id=UUID(current["id"]),
            correlation_id=correlation_id,
            payload={
                "offering_id": str(offering_id),
                "revision": revision,
                "lifecycle": "published",
            },
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_revision(connection, tenant_id, offering_id, revision)
    assert loaded is not None
    return loaded


def test_revision(
    connection: Connection,
    *,
    tenant_id: UUID,
    offering_id: UUID,
    revision: int,
    form_values: Any,
) -> dict[str, Any]:
    current = get_revision(connection, tenant_id, offering_id, revision)
    if current is None:
        raise LookupError("form revision not found")
    if form_values is None:
        form_values = {}
    if not isinstance(form_values, dict):
        raise InvalidFormError("form_values must be an object")
    validate_payload(current["document"], form_values)
    return {
        "valid": True,
        "offering_id": str(offering_id),
        "revision": revision,
        "lifecycle": current["lifecycle"],
    }
