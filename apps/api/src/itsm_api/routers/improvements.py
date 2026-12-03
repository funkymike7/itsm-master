"""Improvement register HTTP API. Tenant from the token. Not execute."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.improvement.service import (
    create_improvement,
    find_idempotency,
    get_improvement,
    improvement_payload,
    list_improvements,
    transition_improvement,
)
from itsm_api.modules.improvement.types import (
    AuditUnavailableError,
    IdentityUnavailableError,
    ImprovementValidationError,
    TransitionError,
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

router = APIRouter(tags=["improvements"])


def _write_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, LookupError):
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Improvement or linked record was not found",
        )
    if isinstance(exc, ImprovementValidationError):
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
    if isinstance(exc, (IdentityUnavailableError, AuditUnavailableError)):
        return error(
            request,
            status=getattr(exc, "http_status", 503),
            title=getattr(exc, "title", "Service Unavailable"),
            code=getattr(exc, "code", "audit_unavailable"),
            detail=str(exc),
        )
    raise exc


@router.post("/improvements")
@router.post("/api/v1/improvements")
def post_improvements(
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
                loaded = get_improvement(conn, user.tenant_id, prior)
                if loaded is None:
                    return error(
                        request,
                        status=409,
                        title="Conflict",
                        code="conflict",
                        detail="Idempotency key is already bound",
                    )
                return as_response(loaded, status_code=200)
            created = create_improvement(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
    except (
        ImprovementValidationError,
        LookupError,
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
                detail="Idempotency key is already bound",
            )
        return _write_error(request, exc)
    return as_response(created, status_code=201)


@router.get("/improvements")
@router.get("/api/v1/improvements")
def get_improvements(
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
        rows = list_improvements(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [improvement_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/improvements/{improvement_id}")
@router.get("/api/v1/improvements/{improvement_id}")
def get_one_improvement(request: Request, user: CurrentUserDep, improvement_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_improvement(conn, user.tenant_id, improvement_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Improvement not found",
        )
    return as_response(payload, status_code=200)


@router.post("/improvements/{improvement_id}/transitions")
@router.post("/api/v1/improvements/{improvement_id}/transitions")
def post_improvement_transition(
    request: Request,
    user: CurrentUserDep,
    improvement_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = transition_improvement(
                conn,
                tenant_id=user.tenant_id,
                improvement_id=improvement_id,
                actor=user.sub,
                body=payload,
                correlation_id=correlation(request),
            )
    except (
        LookupError,
        ImprovementValidationError,
        TransitionError,
        IdentityUnavailableError,
        AuditUnavailableError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(updated, status_code=200)
