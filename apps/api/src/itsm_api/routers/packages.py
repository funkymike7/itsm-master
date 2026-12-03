"""Remediation package registry HTTP API. Tenant from the token."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.automation.service import (
    create_package,
    create_revision,
    find_idempotency,
    get_package,
    get_revision,
    list_packages,
    list_revisions,
)
from itsm_api.modules.automation.types import PackageIntegrityError, PackageValidationError
from itsm_api.modules.outbox.service import OutboxWriteError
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

router = APIRouter(tags=["packages"])


def _page(
    request: Request,
    page_cursor: str | None,
    page_size: str | None,
) -> tuple[int, UUID | None] | Any:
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
    return size, after


def _write_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, PackageIntegrityError):
        return error(
            request,
            status=422,
            title="Unprocessable Entity",
            code="integrity_mismatch",
            detail=str(exc),
        )
    if isinstance(exc, PackageValidationError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail=str(exc),
        )
    if isinstance(exc, (AuditWriteError, OutboxWriteError)):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    if isinstance(exc, IntegrityError):
        return error(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Idempotency key, package_key, version, or display_id is already bound",
        )
    raise exc


@router.post("/packages")
@router.post("/api/v1/packages")
def post_packages(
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
                created = prior
                replay = True
            else:
                created = create_package(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    body=payload,
                    idempotency_key=key,
                    correlation_id=correlation(request),
                )
                replay = False
    except (
        PackageValidationError,
        AuditWriteError,
        OutboxWriteError,
        IntegrityError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=200 if replay else 201)


@router.get("/packages")
@router.get("/api/v1/packages")
def get_packages(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
) -> Any:
    parsed = _page(request, page_cursor, page_size)
    if not isinstance(parsed, tuple):
        return parsed
    size, after = parsed
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_packages(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(UUID(page[-1]["id"]))
    return {"data": page, "next_cursor": next_cursor}


@router.get("/packages/{package_id}")
@router.get("/api/v1/packages/{package_id}")
def get_one_package(request: Request, user: CurrentUserDep, package_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_package(conn, user.tenant_id, package_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Package not found",
        )
    return as_response(payload, status_code=200)


@router.post("/packages/{package_id}/revisions")
@router.post("/api/v1/packages/{package_id}/revisions")
def post_revision(
    request: Request,
    user: CurrentUserDep,
    package_id: UUID,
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
                created = prior
                replay = True
            else:
                created = create_revision(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    package_id=package_id,
                    body=payload,
                    idempotency_key=key,
                    correlation_id=correlation(request),
                )
                replay = False
    except (
        PackageValidationError,
        AuditWriteError,
        OutboxWriteError,
        IntegrityError,
    ) as exc:
        return _write_error(request, exc)
    if created is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Package not found",
        )
    return as_response(created, status_code=200 if replay else 201)


@router.get("/packages/{package_id}/revisions")
@router.get("/api/v1/packages/{package_id}/revisions")
def get_package_revisions(
    request: Request,
    user: CurrentUserDep,
    package_id: UUID,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
) -> Any:
    parsed = _page(request, page_cursor, page_size)
    if not isinstance(parsed, tuple):
        return parsed
    size, after = parsed
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_revisions(
            conn, user.tenant_id, package_id, after=after, limit=size + 1
        )
    if rows is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Package not found",
        )
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(UUID(page[-1]["id"]))
    return {"data": page, "next_cursor": next_cursor}


@router.get("/packages/{package_id}/revisions/{revision_id}")
@router.get("/api/v1/packages/{package_id}/revisions/{revision_id}")
def get_one_revision(
    request: Request,
    user: CurrentUserDep,
    package_id: UUID,
    revision_id: UUID,
) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_revision(conn, user.tenant_id, package_id, revision_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Revision not found",
        )
    return as_response(payload, status_code=200)
