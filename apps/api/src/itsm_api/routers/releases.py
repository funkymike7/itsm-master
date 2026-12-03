"""Release HTTP API. Tenant from the token. Records are not execute."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.releases.service import (
    create_release,
    find_deployment_idempotency,
    find_release_idempotency,
    get_deployment,
    get_release,
    list_deployments,
    list_releases,
    record_deployment,
    release_payload,
    transition_release,
)
from itsm_api.modules.releases.types import (
    AuditUnavailableError,
    IdentityUnavailableError,
    ReleaseValidationError,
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

router = APIRouter(tags=["releases"])


def _write_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, LookupError):
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Release not found",
        )
    if isinstance(exc, ReleaseValidationError):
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


@router.post("/releases")
@router.post("/api/v1/releases")
def post_releases(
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
            prior = find_release_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                loaded = get_release(conn, user.tenant_id, prior)
                if loaded is None:
                    return error(
                        request,
                        status=409,
                        title="Conflict",
                        code="conflict",
                        detail="Idempotency key is already bound",
                    )
                return as_response(loaded, status_code=200)
            created = create_release(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
    except (
        ReleaseValidationError,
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


@router.get("/releases")
@router.get("/api/v1/releases")
def get_releases(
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
        rows = list_releases(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [release_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/releases/{release_id}")
@router.get("/api/v1/releases/{release_id}")
def get_one_release(request: Request, user: CurrentUserDep, release_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_release(conn, user.tenant_id, release_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Release not found",
        )
    return as_response(payload, status_code=200)


@router.post("/releases/{release_id}/transitions")
@router.post("/api/v1/releases/{release_id}/transitions")
def post_release_transition(
    request: Request,
    user: CurrentUserDep,
    release_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = transition_release(
                conn,
                tenant_id=user.tenant_id,
                release_id=release_id,
                actor=user.sub,
                body=payload,
                correlation_id=correlation(request),
            )
    except (
        LookupError,
        ReleaseValidationError,
        TransitionError,
        IdentityUnavailableError,
        AuditUnavailableError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(updated, status_code=200)


@router.get("/releases/{release_id}/deployments")
@router.get("/api/v1/releases/{release_id}/deployments")
def get_release_deployments(request: Request, user: CurrentUserDep, release_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = list_deployments(conn, user.tenant_id, release_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Release not found",
        )
    return payload


@router.post("/releases/{release_id}/deployments")
@router.post("/api/v1/releases/{release_id}/deployments")
def post_release_deployment(
    request: Request,
    user: CurrentUserDep,
    release_id: UUID,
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
            prior = find_deployment_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                loaded = get_deployment(conn, user.tenant_id, prior)
                if loaded is None:
                    return error(
                        request,
                        status=409,
                        title="Conflict",
                        code="conflict",
                        detail="Idempotency key is already bound",
                    )
                return as_response(loaded, status_code=200)
            created = record_deployment(
                conn,
                tenant_id=user.tenant_id,
                release_id=release_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
    except (
        LookupError,
        ReleaseValidationError,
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
