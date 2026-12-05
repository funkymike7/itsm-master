"""Public source registry. Fetch is allowlisted; changes become proposals."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.modules.audit.service import record_event
from itsm_api.modules.intelligence.common import (
    IntelligenceValidationError,
    actor_id,
    dump_row,
    iso,
    next_display,
    utcnow,
)
from itsm_api.modules.intelligence.fetch import (
    BlockedUrlError,
    FetchedPage,
    assert_fetch_allowed,
    fetch_source,
    lab_http_get,
    lab_resolver,
)
from itsm_api.modules.intelligence.proposals import create_proposal
from itsm_api.modules.intelligence.types import LAB_SOURCE_ALLOWLIST
from itsm_api.tenancy import set_tenant_guc


def get_source(
    connection: Connection, tenant_id: UUID, source_id: UUID
) -> dict[str, Any] | None:
    set_tenant_guc(connection, tenant_id)
    row = connection.execute(
        text(
            """
            SELECT * FROM intelligence.knowledge_sources
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": source_id},
    ).mappings().fetchone()
    return dump_row(row) if row else None


def list_sources(connection: Connection, tenant_id: UUID) -> list[dict[str, Any]]:
    set_tenant_guc(connection, tenant_id)
    rows = connection.execute(
        text(
            """
            SELECT * FROM intelligence.knowledge_sources
            WHERE tenant_id = :tenant_id
            ORDER BY display_id ASC
            """
        ),
        {"tenant_id": tenant_id},
    ).mappings()
    return [dump_row(item) for item in rows]


def register_source(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    url = str(body.get("url") or "").strip()
    try:
        host = assert_fetch_allowed(
            url, allowlist=LAB_SOURCE_ALLOWLIST, resolver=lab_resolver
        )
    except BlockedUrlError as exc:
        raise IntelligenceValidationError(str(exc), code=exc.code) from exc
    actor_uuid = actor_id(connection, actor)
    stamp = utcnow(now)
    source_id = uuid4()
    display_id = next_display(connection, tenant_id, "source")
    connection.execute(
        text(
            """
            INSERT INTO intelligence.knowledge_sources (
                id, tenant_id, display_id, url, domain, vendor, product, version,
                authority_tier, license_terms, crawl_permission, refresh_cadence,
                last_checked, last_changed, content_hash, fetch_status, evidence,
                allowlisted, created_at, created_by, updated_at, updated_by
            ) VALUES (
                :id, :tenant_id, :display_id, :url, :domain, :vendor, :product,
                :version, :authority_tier, :license_terms, :crawl_permission,
                :refresh_cadence, NULL, NULL, :content_hash, 'never',
                CAST(:evidence AS jsonb), true,
                :created_at, :created_by, :updated_at, :updated_by
            )
            """
        ),
        {
            "id": source_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "url": url,
            "domain": host,
            "vendor": body.get("vendor"),
            "product": body.get("product"),
            "version": body.get("version"),
            "authority_tier": body.get("authority_tier") or "unverified",
            "license_terms": body.get("license_terms"),
            "crawl_permission": bool(body.get("crawl_permission", True)),
            "refresh_cadence": body.get("refresh_cadence") or "daily",
            "content_hash": body.get("content_hash"),
            "evidence": json.dumps({}),
            "created_at": stamp,
            "created_by": actor_uuid,
            "updated_at": stamp,
            "updated_by": actor_uuid,
        },
    )
    found = get_source(connection, tenant_id, source_id)
    assert found is not None
    return found


def _apply_fetch(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    source: dict[str, Any],
    page: FetchedPage,
    schedule_id: UUID | None,
    run_id: UUID | None,
    now: datetime,
) -> dict[str, Any]:
    actor_uuid = actor_id(connection, actor)
    if page.blocked:
        connection.execute(
            text(
                """
                UPDATE intelligence.knowledge_sources
                SET fetch_status = 'blocked',
                    last_checked = :now,
                    evidence = CAST(:evidence AS jsonb),
                    updated_at = :now,
                    updated_by = :actor_id
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": source["id"],
                "now": now,
                "actor_id": actor_uuid,
                "evidence": json.dumps({"error_code": page.error_code, "url": page.final_url}),
            },
        )
        return {
            "source_id": source["id"],
            "fetch_status": "blocked",
            "proposal_id": None,
            "error_code": page.error_code,
        }
    if page.error_code == "fetch_error":
        connection.execute(
            text(
                """
                UPDATE intelligence.knowledge_sources
                SET fetch_status = 'stale',
                    last_checked = :now,
                    updated_at = :now,
                    updated_by = :actor_id
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": source["id"],
                "now": now,
                "actor_id": actor_uuid,
            },
        )
        return {"source_id": source["id"], "fetch_status": "stale", "proposal_id": None}
    changed = bool(source.get("content_hash") and source["content_hash"] != page.content_hash)
    first = not source.get("content_hash")
    status = "ok"
    proposal = None
    if changed or first or page.contained_instructions:
        status = "ok"
        provenance = {
            "url": page.final_url,
            "title": page.title,
            "retrieved_at": iso(now),
            "excerpt_hash": page.content_hash,
            "version_applicability": source.get("version"),
            "contained_untrusted_instructions": page.contained_instructions,
        }
        proposal = create_proposal(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            now=now,
            body={
                "schedule_id": schedule_id,
                "run_id": run_id,
                "source_id": source["id"],
                "target_kind": "definition",
                "content_hash": page.content_hash,
                "proposed_revision": {
                    "excerpt": page.text[:500],
                    "untrusted_instructions": page.contained_instructions,
                },
                "current_revision": {"content_hash": source.get("content_hash")},
                "provenance": provenance,
                "status": "IN_REVIEW",
            },
        )
    elif first:
        status = "ok"
    connection.execute(
        text(
            """
            UPDATE intelligence.knowledge_sources
            SET fetch_status = :status,
                last_checked = :now,
                last_changed = CASE WHEN :changed THEN :now ELSE last_changed END,
                content_hash = :content_hash,
                evidence = CAST(:evidence AS jsonb),
                updated_at = :now,
                updated_by = :actor_id
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "tenant_id": tenant_id,
            "id": source["id"],
            "status": status,
            "now": now,
            "changed": changed,
            "content_hash": page.content_hash,
            "actor_id": actor_uuid,
            "evidence": json.dumps(
                {
                    "title": page.title,
                    "excerpt_hash": page.content_hash,
                    "contained_untrusted_instructions": page.contained_instructions,
                }
            ),
        },
    )
    if changed:
        record_event(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            action="intelligence.source_changed",
            resource_type="knowledge_source",
            resource_id=str(source["id"]),
            created_by=actor_uuid,
            summary="proposal created; not published",
        )
    return {
        "source_id": source["id"],
        "fetch_status": status,
        "changed": changed,
        "proposal_id": None if proposal is None else proposal["id"],
        "contained_untrusted_instructions": page.contained_instructions,
    }


def refresh_source(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    source_id: UUID,
    schedule_id: UUID | None = None,
    run_id: UUID | None = None,
    now: datetime | None = None,
    http_get: Any | None = None,
    resolver: Any | None = None,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    source = get_source(connection, tenant_id, source_id)
    if source is None:
        raise IntelligenceValidationError("source not found", code="not_found")
    page = fetch_source(
        source["url"],
        allowlist=LAB_SOURCE_ALLOWLIST,
        resolver=resolver or lab_resolver,
        http_get=http_get or lab_http_get,
    )
    return _apply_fetch(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        source=source,
        page=page,
        schedule_id=schedule_id,
        run_id=run_id,
        now=utcnow(now),
    )


def refresh_all_sources(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    schedule_id: UUID | None = None,
    run_id: UUID | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    results = []
    for source in list_sources(connection, tenant_id):
        results.append(
            refresh_source(
                connection,
                tenant_id=tenant_id,
                actor=actor,
                source_id=UUID(str(source["id"])),
                schedule_id=schedule_id,
                run_id=run_id,
                now=now,
            )
        )
    return {"sources": results, "count": len(results)}
