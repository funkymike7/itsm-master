"""Connector registry and authorized lab inventory. Tenant from the token."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.connectors.service import (
    collect_inventory_diagnostics,
    collect_listed_diagnostics,
    create_connector,
    create_target,
    find_connector_idempotency,
    find_target_idempotency,
    get_connector,
    get_target,
    list_connectors,
    list_targets,
    test_connection,
)
from itsm_api.modules.connectors.types import (
    AuditUnavailableError,
    ConnectorCapabilityError,
    ConnectorTargetMissingError,
    ConnectorUnavailableError,
    ConnectorValidationError,
    CredentialUnavailableError,
    IdentityUnavailableError,
    PolicyUnavailableError,
    TargetNotAllowedError,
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

router = APIRouter()

_UNAVAILABLE = (
    IdentityUnavailableError,
    AuditUnavailableError,
    CredentialUnavailableError,
    PolicyUnavailableError,
    ConnectorUnavailableError,
)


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
    if isinstance(exc, ConnectorValidationError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail=str(exc),
        )
    if isinstance(exc, TargetNotAllowedError):
        return error(
            request,
            status=403,
            title="Forbidden",
            code="target_not_allowed",
            detail=str(exc),
        )
    if isinstance(exc, ConnectorCapabilityError):
        return error(
            request,
            status=422,
            title="Unprocessable Entity",
            code="capability_unsupported",
            detail=str(exc),
        )
    if isinstance(exc, ConnectorTargetMissingError):
        return error(
            request,
            status=404,
            title="Not Found",
            code="target_not_found",
            detail=str(exc),
        )
    if isinstance(exc, _UNAVAILABLE):
        return error(
            request,
            status=getattr(exc, "http_status", 503),
            title=getattr(exc, "title", "Service Unavailable"),
            code=getattr(exc, "code", "audit_unavailable"),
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


@router.post("/connectors", tags=["connectors"])
@router.post("/api/v1/connectors", tags=["connectors"])
def post_connectors(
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
            prior = find_connector_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                created = prior
                replay = True
            else:
                created = create_connector(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    body=payload,
                    idempotency_key=key,
                    correlation_id=correlation(request),
                )
                replay = False
    except (ConnectorValidationError, *_UNAVAILABLE, IntegrityError) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=200 if replay else 201)


@router.get("/connectors", tags=["connectors"])
@router.get("/api/v1/connectors", tags=["connectors"])
def get_connectors(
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
        rows = list_connectors(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(UUID(page[-1]["id"]))
    return {"data": page, "next_cursor": next_cursor}


@router.get("/connectors/{connector_id}", tags=["connectors"])
@router.get("/api/v1/connectors/{connector_id}", tags=["connectors"])
def get_one_connector(request: Request, user: CurrentUserDep, connector_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_connector(conn, user.tenant_id, connector_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Connector not found",
        )
    return as_response(payload, status_code=200)


@router.post("/connectors/{connector_id}/test-connection", tags=["connectors"])
@router.post("/api/v1/connectors/{connector_id}/test-connection", tags=["connectors"])
def post_test_connection(request: Request, user: CurrentUserDep, connector_id: UUID) -> Any:
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            payload = test_connection(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                connector_id=connector_id,
                correlation_id=correlation(request),
            )
    except (
        ConnectorValidationError,
        ConnectorCapabilityError,
        *_UNAVAILABLE,
    ) as exc:
        return _write_error(request, exc)
    if not payload:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Connector not found",
        )
    return as_response(payload, status_code=200)


@router.post("/connectors/{connector_id}/diagnostics", tags=["connectors"])
@router.post("/api/v1/connectors/{connector_id}/diagnostics", tags=["connectors"])
def post_connector_diagnostics(
    request: Request,
    user: CurrentUserDep,
    connector_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            result = collect_inventory_diagnostics(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                connector_id=connector_id,
                target_id=str(payload.get("target_id") or ""),
                correlation_id=correlation(request),
            )
    except (
        ConnectorValidationError,
        TargetNotAllowedError,
        ConnectorCapabilityError,
        ConnectorTargetMissingError,
        *_UNAVAILABLE,
    ) as exc:
        return _write_error(request, exc)
    return as_response(result, status_code=200)


@router.post("/targets", tags=["targets"])
@router.post("/api/v1/targets", tags=["targets"])
def post_targets(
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
            prior = find_target_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                created = prior
                replay = True
            else:
                created = create_target(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    body=payload,
                    idempotency_key=key,
                    correlation_id=correlation(request),
                )
                replay = False
    except (ConnectorValidationError, *_UNAVAILABLE, IntegrityError) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=200 if replay else 201)


@router.get("/targets", tags=["targets"])
@router.get("/api/v1/targets", tags=["targets"])
def get_targets(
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
        rows = list_targets(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(UUID(page[-1]["id"]))
    return {"data": page, "next_cursor": next_cursor}


@router.get("/targets/{target_uuid}", tags=["targets"])
@router.get("/api/v1/targets/{target_uuid}", tags=["targets"])
def get_one_target(request: Request, user: CurrentUserDep, target_uuid: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_target(conn, user.tenant_id, target_uuid)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Target not found",
        )
    return as_response(payload, status_code=200)


@router.post("/targets/{target_uuid}/diagnostics", tags=["targets"])
@router.post("/api/v1/targets/{target_uuid}/diagnostics", tags=["targets"])
def post_target_diagnostics(request: Request, user: CurrentUserDep, target_uuid: UUID) -> Any:
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            result = collect_listed_diagnostics(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                target_uuid=target_uuid,
                correlation_id=correlation(request),
            )
    except (
        ConnectorValidationError,
        TargetNotAllowedError,
        ConnectorCapabilityError,
        ConnectorTargetMissingError,
        *_UNAVAILABLE,
    ) as exc:
        return _write_error(request, exc)
    if result is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Target not found",
        )
    return as_response(result, status_code=200)
