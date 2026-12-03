"""IT asset HTTP API. Tenant comes from the token; body tenant_id is ignored."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Header, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.assets.service import (
    asset_payload,
    create_asset,
    find_idempotency,
    get_asset,
    list_assets,
    transition_asset,
    update_asset,
)
from itsm_api.modules.assets.types import (
    AssetValidationError,
    AuditUnavailableError,
    IdentityUnavailableError,
    TransitionError,
    VersionConflict,
)
from itsm_api.modules.requests.http import (
    MAX_PAGE_SIZE,
    as_response,
    correlation,
    decode_cursor,
    encode_cursor,
    error,
    parse_if_match,
    parse_page_size,
    require_idempotency,
)
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["assets"])


def _write_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, LookupError):
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Asset not found"
        )
    if isinstance(exc, AssetValidationError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail=str(exc),
        )
    if isinstance(exc, TransitionError):
        return error(
            request,
            status=409,
            title="Conflict",
            code="invalid_transition",
            detail=str(exc),
        )
    if isinstance(exc, VersionConflict):
        return error(
            request,
            status=412,
            title="Precondition Failed",
            code="version_conflict",
            detail="If-Match does not match the current record_version",
        )
    if isinstance(exc, (IdentityUnavailableError, AuditUnavailableError)):
        return error(
            request,
            status=getattr(exc, "http_status", 503),
            title=getattr(exc, "title", "Service Unavailable"),
            code=getattr(exc, "code", "audit_unavailable"),
            detail=str(exc),
        )
    raise exc


@router.post("/assets")
@router.post("/api/v1/assets")
def post_assets(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any], Body()],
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
            prior = find_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                loaded = get_asset(conn, user.tenant_id, prior)
                if loaded is None:
                    return error(
                        request,
                        status=409,
                        title="Conflict",
                        code="conflict",
                        detail="Idempotency key is already bound",
                    )
                return as_response(loaded, status_code=200)
            created = create_asset(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
    except (
        AssetValidationError,
        IdentityUnavailableError,
        AuditUnavailableError,
        IntegrityError,
    ) as exc:
        if isinstance(exc, IntegrityError):
            return error(
                request,
                status=409,
                title="Conflict",
                code="conflict",
                detail="Idempotency key or asset_tag is already bound",
            )
        return _write_error(request, exc)
    return as_response(created, status_code=201)


@router.get("/assets")
@router.get("/api/v1/assets")
def get_assets(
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
        rows = list_assets(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [asset_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/assets/{asset_id}")
@router.get("/api/v1/assets/{asset_id}")
def get_one_asset(request: Request, user: CurrentUserDep, asset_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_asset(conn, user.tenant_id, asset_id)
    if payload is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Asset not found"
        )
    return as_response(payload, status_code=200)


@router.patch("/assets/{asset_id}")
@router.patch("/api/v1/assets/{asset_id}")
def patch_asset(
    request: Request,
    user: CurrentUserDep,
    asset_id: UUID,
    body: Annotated[dict[str, Any], Body()],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    version = parse_if_match(if_match)
    if version is None:
        return error(
            request,
            status=428,
            title="Precondition Required",
            code="if_match_required",
            detail="If-Match with the current ETag is required for PATCH",
        )
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = update_asset(
                conn,
                tenant_id=user.tenant_id,
                asset_id=asset_id,
                actor=user.sub,
                body=payload,
                expected_version=version,
                correlation_id=correlation(request),
            )
    except (
        LookupError,
        AssetValidationError,
        VersionConflict,
        IdentityUnavailableError,
        AuditUnavailableError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(updated, status_code=200)


@router.post("/assets/{asset_id}/transitions")
@router.post("/api/v1/assets/{asset_id}/transitions")
def post_asset_transition(
    request: Request,
    user: CurrentUserDep,
    asset_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = transition_asset(
                conn,
                tenant_id=user.tenant_id,
                asset_id=asset_id,
                actor=user.sub,
                body=payload,
                correlation_id=correlation(request),
            )
    except (
        LookupError,
        AssetValidationError,
        TransitionError,
        IdentityUnavailableError,
        AuditUnavailableError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(updated, status_code=200)
