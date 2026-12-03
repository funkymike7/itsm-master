"""Package writes share a transaction with audit. Revisions are immutable."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.automation.types import (
    LIFECYCLES,
    PACKAGE_CREATED,
    PACKAGE_REVISED,
    PackageValidationError,
    digest_sha256,
    validate_package_body,
)
from itsm_api.modules.outbox.service import enqueue

_PACKAGE_SELECT = """
    SELECT p.id, p.tenant_id, p.display_id, p.package_key, p.lifecycle,
           p.current_revision_id, p.created_at, p.updated_at, p.record_version,
           r.revision, r.version, r.digest_sha256, r.digest_algorithm,
           r.platform, r.compatibility, r.allowed_capabilities,
           r.allowed_environments, r.risk, r.timeout_seconds, r.concurrency,
           r.prerequisites, r.validation, r.rollback_applicability, r.files,
           t.id AS template_id, t.display_id AS template_display_id, t.name AS template_name
    FROM automation.packages p
    LEFT JOIN automation.revisions r
      ON r.tenant_id = p.tenant_id AND r.id = p.current_revision_id
    LEFT JOIN automation.templates t
      ON t.tenant_id = p.tenant_id AND t.package_id = p.id
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


_COUNTER_SQL = {
    "package": """
        INSERT INTO automation.package_counters (tenant_id, last_value)
        VALUES (:tenant_id, 1)
        ON CONFLICT (tenant_id) DO UPDATE
        SET last_value = automation.package_counters.last_value + 1
        RETURNING last_value
        """,
    "template": """
        INSERT INTO automation.template_counters (tenant_id, last_value)
        VALUES (:tenant_id, 1)
        ON CONFLICT (tenant_id) DO UPDATE
        SET last_value = automation.template_counters.last_value + 1
        RETURNING last_value
        """,
}


def _next_id(connection: Connection, tenant_id: UUID, *, kind: str) -> str:
    sql = _COUNTER_SQL.get(kind)
    if sql is None:
        raise PackageValidationError("unknown display counter")
    row = connection.execute(text(sql), {"tenant_id": tenant_id}).fetchone()
    assert row is not None
    prefix = "PKG" if kind == "package" else "TPL"
    return f"{prefix}-{int(row.last_value):07d}"


def _load(value: Any) -> Any:
    if value is None:
        return None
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


def _dump(value: Any) -> str:
    return json.dumps(value if value is not None else {})


def package_payload(row: Any, *, include_files: bool = True) -> dict[str, Any]:
    files = _load(row.files) or {}
    template = None
    if getattr(row, "template_id", None):
        template = {
            "id": str(row.template_id),
            "display_id": row.template_display_id,
            "name": row.template_name,
        }
    payload = {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "package_key": row.package_key,
        "lifecycle": row.lifecycle,
        "current_revision_id": (
            str(row.current_revision_id) if row.current_revision_id else None
        ),
        "revision": int(row.revision) if getattr(row, "revision", None) is not None else None,
        "version": row.version,
        "digest_sha256": row.digest_sha256,
        "digest_algorithm": row.digest_algorithm,
        "platform": row.platform,
        "compatibility": _load(row.compatibility) or {},
        "allowed_capabilities": _load(row.allowed_capabilities) or [],
        "allowed_environments": _load(row.allowed_environments) or [],
        "risk": row.risk,
        "timeout_seconds": int(row.timeout_seconds) if row.timeout_seconds is not None else None,
        "concurrency": int(row.concurrency) if row.concurrency is not None else None,
        "prerequisites": _load(row.prerequisites) or {},
        "validation": _load(row.validation) or {},
        "rollback_applicability": row.rollback_applicability,
        "template": template,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }
    if include_files:
        payload["files"] = files
    return payload


def get_package(
    connection: Connection, tenant_id: UUID, package_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_PACKAGE_SELECT + " WHERE p.tenant_id = :tenant_id AND p.id = :id"),
        {"tenant_id": tenant_id, "id": package_id},
    ).fetchone()
    return package_payload(row) if row else None


def list_packages(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[dict[str, Any]]:
    clauses = ["p.tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("p.id > :after")
        params["after"] = after
    sql = (
        _PACKAGE_SELECT
        + " WHERE "
        + " AND ".join(clauses)
        + " ORDER BY p.id ASC LIMIT :limit"
    )
    rows = connection.execute(text(sql), params).fetchall()
    return [package_payload(row, include_files=False) for row in rows]


def list_revisions(
    connection: Connection,
    tenant_id: UUID,
    package_id: UUID,
    *,
    after: UUID | None,
    limit: int,
) -> list[dict[str, Any]] | None:
    package = connection.execute(
        text(
            "SELECT id FROM automation.packages "
            "WHERE tenant_id = :tenant_id AND id = :id"
        ),
        {"tenant_id": tenant_id, "id": package_id},
    ).fetchone()
    if package is None:
        return None
    clauses = ["tenant_id = :tenant_id", "package_id = :package_id"]
    params: dict[str, Any] = {
        "tenant_id": tenant_id,
        "package_id": package_id,
        "limit": limit,
    }
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    rows = connection.execute(
        text(
            """
            SELECT id, package_id, revision, version, digest_sha256, digest_algorithm,
                   platform, compatibility, allowed_capabilities, allowed_environments,
                   risk, timeout_seconds, concurrency, prerequisites, validation,
                   rollback_applicability, files, created_at, record_version
            FROM automation.revisions
            WHERE """
            + " AND ".join(clauses)
            + " ORDER BY id ASC LIMIT :limit"
        ),
        params,
    ).fetchall()
    results: list[dict[str, Any]] = []
    for row in rows:
        item = {
            "id": str(row.id),
            "package_id": str(row.package_id),
            "revision": int(row.revision),
            "version": row.version,
            "digest_sha256": row.digest_sha256,
            "digest_algorithm": row.digest_algorithm,
            "platform": row.platform,
            "risk": row.risk,
            "timeout_seconds": int(row.timeout_seconds),
            "concurrency": int(row.concurrency),
            "rollback_applicability": row.rollback_applicability,
            "created_at": _iso(row.created_at),
            "record_version": int(row.record_version),
        }
        results.append(item)
    return results


def get_revision(
    connection: Connection, tenant_id: UUID, package_id: UUID, revision_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, package_id, revision, version, digest_sha256, digest_algorithm,
                   platform, compatibility, allowed_capabilities, allowed_environments,
                   risk, timeout_seconds, concurrency, prerequisites, validation,
                   rollback_applicability, files, created_at, updated_at, record_version
            FROM automation.revisions
            WHERE tenant_id = :tenant_id AND package_id = :package_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "package_id": package_id, "id": revision_id},
    ).fetchone()
    if row is None:
        return None
    files = _load(row.files) or {}
    return {
        "id": str(row.id),
        "package_id": str(row.package_id),
        "revision": int(row.revision),
        "version": row.version,
        "digest_sha256": row.digest_sha256,
        "digest_algorithm": row.digest_algorithm,
        "platform": row.platform,
        "compatibility": _load(row.compatibility) or {},
        "allowed_capabilities": _load(row.allowed_capabilities) or [],
        "allowed_environments": _load(row.allowed_environments) or [],
        "risk": row.risk,
        "timeout_seconds": int(row.timeout_seconds),
        "concurrency": int(row.concurrency),
        "prerequisites": _load(row.prerequisites) or {},
        "validation": _load(row.validation) or {},
        "rollback_applicability": row.rollback_applicability,
        "files": files,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def find_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT package_id, revision_id, kind
            FROM automation.idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    if row.kind == "revision":
        return get_revision(connection, tenant_id, row.package_id, row.revision_id)
    return get_package(connection, tenant_id, row.package_id)


def _bind_idempotency(
    connection: Connection,
    *,
    tenant_id: UUID,
    key: str | None,
    package_id: UUID,
    revision_id: UUID,
    kind: str,
) -> None:
    if not key:
        return
    connection.execute(
        text(
            """
            INSERT INTO automation.idempotency_keys (
                tenant_id, key, package_id, revision_id, kind, created_at
            )
            VALUES (:tenant_id, :key, :package_id, :revision_id, :kind, now())
            """
        ),
        {
            "tenant_id": tenant_id,
            "key": key,
            "package_id": package_id,
            "revision_id": revision_id,
            "kind": kind,
        },
    )


def _insert_revision(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor_id: UUID,
    package_id: UUID,
    cleaned: dict[str, Any],
    revision_id: UUID | None = None,
) -> UUID:
    next_row = connection.execute(
        text(
            """
            SELECT COALESCE(MAX(revision), 0) + 1 AS next_revision
            FROM automation.revisions
            WHERE tenant_id = :tenant_id AND package_id = :package_id
            """
        ),
        {"tenant_id": tenant_id, "package_id": package_id},
    ).fetchone()
    revision_number = int(next_row.next_revision) if next_row is not None else 1
    rid = revision_id or uuid4()
    files = cleaned["files"]
    digest = cleaned["digest_sha256"]
    if digest_sha256(files) != digest:
        raise PackageValidationError("internal digest mismatch")
    connection.execute(
        text(
            """
            INSERT INTO automation.revisions (
                id, tenant_id, package_id, revision, version,
                digest_sha256, digest_algorithm, platform, compatibility,
                allowed_capabilities, allowed_environments, risk,
                timeout_seconds, concurrency, prerequisites, validation,
                rollback_applicability, files,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :package_id, :revision, :version,
                :digest_sha256, 'sha256', :platform, CAST(:compatibility AS jsonb),
                CAST(:allowed_capabilities AS jsonb),
                CAST(:allowed_environments AS jsonb), :risk,
                :timeout_seconds, :concurrency, CAST(:prerequisites AS jsonb),
                CAST(:validation AS jsonb), :rollback_applicability,
                CAST(:files AS jsonb),
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": rid,
            "tenant_id": tenant_id,
            "package_id": package_id,
            "revision": revision_number,
            "version": cleaned["version"],
            "digest_sha256": digest,
            "platform": cleaned["platform"],
            "compatibility": _dump(cleaned["compatibility"]),
            "allowed_capabilities": _dump(cleaned["allowed_capabilities"]),
            "allowed_environments": _dump(cleaned["allowed_environments"]),
            "risk": cleaned["risk"],
            "timeout_seconds": cleaned["timeout_seconds"],
            "concurrency": cleaned["concurrency"],
            "prerequisites": _dump(cleaned["prerequisites"]),
            "validation": _dump(cleaned["validation"]),
            "rollback_applicability": cleaned["rollback_applicability"],
            "files": _dump(files),
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            UPDATE automation.packages
            SET current_revision_id = :revision_id,
                package_key = :package_key,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = CASE
                    WHEN :revision > 1 THEN record_version + 1
                    ELSE record_version
                END
            WHERE tenant_id = :tenant_id AND id = :package_id
            """
        ),
        {
            "revision_id": rid,
            "package_key": cleaned["package_key"],
            "revision": revision_number,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "package_id": package_id,
        },
    )
    return rid


def create_package(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
    lifecycle: str = "draft",
    package_id: UUID | None = None,
    revision_id: UUID | None = None,
    template_name: str | None = None,
    template_id: UUID | None = None,
    template_display_id: str | None = None,
) -> dict[str, Any]:
    cleaned = validate_package_body(body)
    if lifecycle not in LIFECYCLES:
        raise PackageValidationError(f"lifecycle must be one of {', '.join(LIFECYCLES)}")
    actor_id = _actor_id(connection, actor)
    raw_id = body.get("id")
    try:
        package_uuid = package_id or (UUID(str(raw_id)) if raw_id else uuid4())
    except (ValueError, TypeError) as exc:
        raise PackageValidationError("id must be a UUID") from exc
    display_id = cleaned["display_id"] or _next_id(connection, tenant_id, kind="package")
    connection.execute(
        text(
            """
            INSERT INTO automation.packages (
                id, tenant_id, display_id, package_key, lifecycle,
                current_revision_id,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :package_key, :lifecycle,
                NULL,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": package_uuid,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "package_key": cleaned["package_key"],
            "lifecycle": lifecycle,
            "actor_id": actor_id,
        },
    )
    rid = _insert_revision(
        connection,
        tenant_id=tenant_id,
        actor_id=actor_id,
        package_id=package_uuid,
        cleaned=cleaned,
        revision_id=revision_id,
    )
    if template_name:
        tpl_display = template_display_id or _next_id(
            connection, tenant_id, kind="template"
        )
        connection.execute(
            text(
                """
                INSERT INTO automation.templates (
                    id, tenant_id, display_id, package_id, revision_id, name, risk,
                    created_at, created_by, updated_at, updated_by, record_version
                )
                VALUES (
                    :id, :tenant_id, :display_id, :package_id, :revision_id, :name, :risk,
                    now(), :actor_id, now(), :actor_id, 1
                )
                """
            ),
            {
                "id": template_id or uuid4(),
                "tenant_id": tenant_id,
                "display_id": tpl_display,
                "package_id": package_uuid,
                "revision_id": rid,
                "name": template_name,
                "risk": cleaned["risk"],
                "actor_id": actor_id,
            },
        )
    _bind_idempotency(
        connection,
        tenant_id=tenant_id,
        key=idempotency_key,
        package_id=package_uuid,
        revision_id=rid,
        kind="package",
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="remediation.package_created",
        resource_type="automation.packages",
        resource_id=str(package_uuid),
        correlation_id=correlation_id,
        summary=f"Created {display_id} digest={cleaned['digest_sha256'][:12]}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=PACKAGE_CREATED,
        aggregate_id=package_uuid,
        correlation_id=correlation_id,
        payload={
            "display_id": display_id,
            "digest_sha256": cleaned["digest_sha256"],
            "version": cleaned["version"],
        },
        created_by=actor_id,
    )
    created = get_package(connection, tenant_id, package_uuid)
    assert created is not None
    return created


def create_revision(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    package_id: UUID,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any] | None:
    existing = connection.execute(
        text(
            "SELECT id, package_key FROM automation.packages "
            "WHERE tenant_id = :tenant_id AND id = :id"
        ),
        {"tenant_id": tenant_id, "id": package_id},
    ).fetchone()
    if existing is None:
        return None
    payload = dict(body)
    payload.setdefault("package_key", existing.package_key)
    cleaned = validate_package_body(payload)
    if cleaned["package_key"] != existing.package_key:
        raise PackageValidationError("package_key cannot change across revisions")
    actor_id = _actor_id(connection, actor)
    rid = _insert_revision(
        connection,
        tenant_id=tenant_id,
        actor_id=actor_id,
        package_id=package_id,
        cleaned=cleaned,
    )
    _bind_idempotency(
        connection,
        tenant_id=tenant_id,
        key=idempotency_key,
        package_id=package_id,
        revision_id=rid,
        kind="revision",
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="remediation.package_revised",
        resource_type="automation.revisions",
        resource_id=str(rid),
        correlation_id=correlation_id,
        summary=f"Revised {existing.package_key} digest={cleaned['digest_sha256'][:12]}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=PACKAGE_REVISED,
        aggregate_id=package_id,
        correlation_id=correlation_id,
        payload={
            "revision_id": str(rid),
            "digest_sha256": cleaned["digest_sha256"],
            "version": cleaned["version"],
        },
        created_by=actor_id,
    )
    created = get_revision(connection, tenant_id, package_id, rid)
    assert created is not None
    return created
