"""Tenant list and fetch. Tenant comes from the token; body tenant_id is ignored."""

from __future__ import annotations

import base64
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Query, Request
from sqlalchemy import text

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.errors import problem_response
from itsm_api.modules.audit.service import AuditWriteError, upsert_setting_with_audit
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["tenancy"])

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def encode_cursor(tenant_id: UUID) -> str:
    return base64.urlsafe_b64encode(tenant_id.bytes).decode("ascii").rstrip("=")


def decode_cursor(raw: str) -> UUID | None:
    try:
        padded = raw + "=" * ((4 - len(raw) % 4) % 4)
        return UUID(bytes=base64.urlsafe_b64decode(padded.encode("ascii")))
    except (ValueError, TypeError):
        return None


def parse_page_size(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return DEFAULT_PAGE_SIZE
    try:
        value = int(raw)
    except ValueError:
        return None
    if value < 1 or value > MAX_PAGE_SIZE:
        return None
    return value


def _tenant_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "slug": row.slug,
        "name": row.name,
        "record_version": int(row.record_version),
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


def _list_tenants(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None,
    page_size: str | None,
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
            "SELECT id, slug, name, record_version FROM tenant.tenants "
            "ORDER BY id ASC LIMIT :limit"
        )
        params: dict[str, Any] = {"limit": size + 1}
    else:
        sql = (
            "SELECT id, slug, name, record_version FROM tenant.tenants "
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
    return {"data": [_tenant_payload(row) for row in page], "next_cursor": next_cursor}


def _get_tenant(request: Request, user: CurrentUserDep, tenant_id: UUID) -> Any:
    _ = request.query_params.get("tenant_id")
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        row = conn.execute(
            text(
                "SELECT id, slug, name, record_version FROM tenant.tenants WHERE id = :id"
            ),
            {"id": tenant_id},
        ).fetchone()
    if row is None:
        return problem_response(
            status=404,
            title="Not Found",
            code="not_found",
            detail="Tenant not found",
            instance=request.url.path,
            correlation_id=request.headers.get("x-correlation-id"),
        )
    return _tenant_payload(row)


def _create_tenant_forbidden(request: Request, user: CurrentUserDep) -> Any:
    _ = user
    return problem_response(
        status=403,
        title="Forbidden",
        code="forbidden",
        detail="Tenant creation is not available in Phase 1; lab tenants are seeded.",
        instance=request.url.path,
        correlation_id=request.headers.get("x-correlation-id"),
    )


@router.get("/tenants")
@router.get("/api/v1/tenants")
def list_tenants(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
) -> Any:
    return _list_tenants(request, user, page_cursor, page_size)


@router.get("/tenants/{tenant_id}")
@router.get("/api/v1/tenants/{tenant_id}")
def get_tenant(request: Request, user: CurrentUserDep, tenant_id: UUID) -> Any:
    return _get_tenant(request, user, tenant_id)


@router.post("/tenants")
@router.post("/api/v1/tenants")
def create_tenant(request: Request, user: CurrentUserDep) -> Any:
    return _create_tenant_forbidden(request, user)


@router.put("/tenants/settings/{key}")
@router.put("/api/v1/tenants/settings/{key}")
def put_tenant_setting(
    request: Request,
    user: CurrentUserDep,
    key: str,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    """Mutating tenant write. Audit is required in the same transaction."""
    _ = request.query_params.get("tenant_id")
    payload = body or {}
    value = payload.get("value", payload)
    if not isinstance(value, dict):
        value = {"value": value}
    correlation_raw = request.headers.get("x-correlation-id")
    correlation_id = None
    if correlation_raw:
        try:
            correlation_id = UUID(correlation_raw)
        except ValueError:
            correlation_id = None
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            return upsert_setting_with_audit(
                conn,
                tenant_id=user.tenant_id,
                key=key,
                value=value,
                actor=user.sub,
                correlation_id=correlation_id,
            )
    except AuditWriteError:
        return problem_response(
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
            instance=request.url.path,
            correlation_id=request.headers.get("x-correlation-id"),
        )
