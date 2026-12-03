"""G8 execution authorization HTTP API. Tenant from the token."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.approval.service import (
    create_decision,
    find_idempotency,
    list_decisions,
    refresh_decision,
)
from itsm_api.modules.approval.types import (
    ApprovalExpiredError,
    ApprovalValidationError,
    AuditUnavailableError,
    IdentityUnavailableError,
    RejectedSolutionError,
    SelfApprovalError,
)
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

router = APIRouter(tags=["approvals"])

_UNAVAILABLE = (IdentityUnavailableError, AuditUnavailableError)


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
    if isinstance(exc, SelfApprovalError):
        return error(
            request,
            status=403,
            title="Forbidden",
            code=exc.code,
            detail=str(exc),
        )
    if isinstance(exc, RejectedSolutionError):
        return error(
            request,
            status=403,
            title="Forbidden",
            code=exc.code,
            detail=str(exc),
        )
    if isinstance(exc, ApprovalExpiredError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code=exc.code,
            detail=str(exc),
        )
    if isinstance(exc, ApprovalValidationError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail=str(exc),
        )
    if isinstance(exc, _UNAVAILABLE):
        code = getattr(exc, "code", "audit_unavailable")
        return error(
            request,
            status=503,
            title="Service Unavailable",
            code=code,
            detail=str(exc),
        )
    if isinstance(exc, IntegrityError):
        return error(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Idempotency key or display_id is already bound",
        )
    raise exc


@router.post("/approvals")
@router.post("/api/v1/approvals")
def post_approvals(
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
                created = create_decision(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    body=payload,
                    idempotency_key=key,
                    correlation_id=correlation(request),
                )
                replay = False
    except (
        SelfApprovalError,
        RejectedSolutionError,
        ApprovalExpiredError,
        ApprovalValidationError,
        IdentityUnavailableError,
        AuditUnavailableError,
        IntegrityError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=200 if replay else 201)


@router.get("/approvals")
@router.get("/api/v1/approvals")
def get_approvals(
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
        rows = list_decisions(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(UUID(page[-1]["id"]))
    return {"data": page, "next_cursor": next_cursor}


@router.get("/approvals/{decision_id}")
@router.get("/api/v1/approvals/{decision_id}")
def get_one_approval(
    request: Request, user: CurrentUserDep, decision_id: UUID
) -> Any:
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            payload = refresh_decision(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                decision_id=decision_id,
                correlation_id=correlation(request),
            )
    except _UNAVAILABLE as exc:
        return _write_error(request, exc)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Approval not found",
        )
    return as_response(payload, status_code=200)


@router.post("/approvals/{decision_id}/check")
@router.post("/api/v1/approvals/{decision_id}/check")
def post_check(
    request: Request,
    user: CurrentUserDep,
    decision_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            result = refresh_decision(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                decision_id=decision_id,
                observed=payload,
                correlation_id=correlation(request),
            )
    except (*_UNAVAILABLE, ApprovalValidationError) as exc:
        return _write_error(request, exc)
    if result is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Approval not found",
        )
    return as_response(result, status_code=200)
