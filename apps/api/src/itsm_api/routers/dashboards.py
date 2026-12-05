"""Executive dashboard HTTP API. Tenant from the token. Compute on read."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.dashboards.service import (
    compute_executive,
    create_snapshot,
    find_snapshot_idempotency,
    get_snapshot,
    list_snapshots,
    snapshot_payload,
)
from itsm_api.modules.dashboards.types import AuditUnavailableError, IdentityUnavailableError
from itsm_api.modules.reports.service import include_tokens, refresh_lab_reports
from itsm_api.modules.requests.http import (
    MAX_PAGE_SIZE,
    as_response,
    correlation,
    decode_cursor,
    encode_cursor,
    error,
    parse_page_size,
    require_idempotency,
)
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["dashboards"])


def _write_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, (IdentityUnavailableError, AuditUnavailableError)):
        return error(
            request,
            status=getattr(exc, "http_status", 503),
            title=getattr(exc, "title", "Service Unavailable"),
            code=getattr(exc, "code", "audit_unavailable"),
            detail=str(exc),
        )
    raise exc


@router.get("/dashboards/executive")
@router.get("/api/v1/dashboards/executive")
def get_executive_dashboard(
    request: Request,
    user: CurrentUserDep,
    include: str | None = Query(None),
    tenant_id: str | None = Query(None),
) -> Any:
    _ = request
    _ = tenant_id  # JWT GUC only; query tenant_id is ignored
    tokens = include_tokens(include)
    engine = get_engine()
    if "reports" in tokens:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            payload = compute_executive(conn, user.tenant_id)
            payload["reports"] = refresh_lab_reports(conn, tenant_id=user.tenant_id, actor=user.sub)
            return payload
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        return compute_executive(conn, user.tenant_id)


@router.get("/dashboards/executive/snapshots")
@router.get("/api/v1/dashboards/executive/snapshots")
def get_executive_snapshots(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
) -> Any:
    size = parse_page_size(page_size)
    if size is None:
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_page_size",
            detail=f"page[size] must be an integer from 1 to {MAX_PAGE_SIZE}",
        )
    after = decode_cursor(page_cursor) if page_cursor else None
    if page_cursor and after is None:
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_page_cursor",
            detail="page[cursor] is not a valid cursor",
        )
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_snapshots(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [snapshot_payload(row) for row in page], "next_cursor": next_cursor}


@router.post("/dashboards/executive/snapshots")
@router.post("/api/v1/dashboards/executive/snapshots")
def post_executive_snapshot(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any] | None, Body()] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    key = require_idempotency(request)
    if not isinstance(key, str):
        return key
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            prior = find_snapshot_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                loaded = get_snapshot(conn, user.tenant_id, prior)
                if loaded is None:
                    return error(
                        request,
                        status=409,
                        title="Conflict",
                        code="conflict",
                        detail="Idempotency key is already bound",
                    )
                return as_response(loaded, status_code=200)
            created = create_snapshot(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
    except (IdentityUnavailableError, AuditUnavailableError, IntegrityError) as exc:
        if isinstance(exc, IntegrityError):
            return error(
                request,
                status=409,
                title="Conflict",
                code="conflict",
                detail="Idempotency key is already bound",
            )
        return _write_error(request, exc)
    return as_response(created, status_code=201)
