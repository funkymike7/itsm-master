"""List audit events for the caller's tenant. Cursor pagination, never offset."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import text

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.errors import problem_response
from itsm_api.routers.tenants import decode_cursor, encode_cursor, parse_page_size
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["audit"])

MAX_PAGE_SIZE = 200


def _event_payload(row: Any) -> dict[str, Any]:
    occurred = row.occurred_at
    occurred_at = occurred.isoformat() if hasattr(occurred, "isoformat") else str(occurred)
    return {
        "id": str(row.id),
        "tenant_id": str(row.tenant_id),
        "actor": row.actor,
        "action": row.action,
        "resource_type": row.resource_type,
        "resource_id": row.resource_id,
        "correlation_id": str(row.correlation_id) if row.correlation_id else None,
        "occurred_at": occurred_at,
        "summary": row.summary,
    }


def _invalid_page(request: Request, *, code: str, detail: str):
    return problem_response(
        status=400,
        title="Bad Request",
        code=code,
        detail=detail,
        instance=request.url.path,
        correlation_id=request.headers.get("x-correlation-id"),
    )


@router.get("/audit/events")
@router.get("/api/v1/audit/events")
def list_audit_events(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
) -> Any:
    _ = request.query_params.get("tenant_id")
    size = parse_page_size(page_size)
    if size is None:
        return _invalid_page(
            request,
            code="invalid_page_size",
            detail=f"page[size] must be an integer from 1 to {MAX_PAGE_SIZE}",
        )
    after: UUID | None = None
    if page_cursor:
        after = decode_cursor(page_cursor)
        if after is None:
            return _invalid_page(
                request,
                code="invalid_page_cursor",
                detail="page[cursor] is not a valid cursor",
            )

    if after is None:
        sql = (
            "SELECT id, tenant_id, actor, action, resource_type, resource_id, "
            "correlation_id, occurred_at, summary FROM audit.events "
            "ORDER BY id ASC LIMIT :limit"
        )
        params: dict[str, Any] = {"limit": size + 1}
    else:
        sql = (
            "SELECT id, tenant_id, actor, action, resource_type, resource_id, "
            "correlation_id, occurred_at, summary FROM audit.events "
            "WHERE id > :after ORDER BY id ASC LIMIT :limit"
        )
        params = {"after": after, "limit": size + 1}

    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = conn.execute(text(sql), params).fetchall()

    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [_event_payload(row) for row in page], "next_cursor": next_cursor}
