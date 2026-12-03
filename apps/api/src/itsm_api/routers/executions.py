"""Gated lab mock executions. Tenant from the token. No unmanaged targets."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.execution.service import (
    create_execution,
    find_idempotency,
    get_execution,
)
from itsm_api.modules.execution.types import (
    AuditUnavailableError,
    ExecutionValidationError,
    GateError,
    IdentityUnavailableError,
    MissingExecutionError,
    PolicyUnavailableError,
    RunnerUnavailableError,
)
from itsm_api.modules.execution.validate import (
    create_validation,
    find_validation_idempotency,
)
from itsm_api.modules.requests.http import (
    as_response,
    correlation,
    error,
    require_idempotency,
)
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["execution"])

_UNAVAILABLE = (
    IdentityUnavailableError,
    AuditUnavailableError,
    PolicyUnavailableError,
    RunnerUnavailableError,
)


def _write_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, GateError):
        return error(
            request,
            status=exc.http_status,
            title=exc.title,
            code=exc.code,
            detail=str(exc),
        )
    if isinstance(exc, ExecutionValidationError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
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


@router.post("/executions")
@router.post("/api/v1/executions")
def post_executions(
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
                created = create_execution(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    body=payload,
                    idempotency_key=key,
                    correlation_id=correlation(request),
                )
                replay = False
    except (
        GateError,
        ExecutionValidationError,
        IdentityUnavailableError,
        AuditUnavailableError,
        PolicyUnavailableError,
        RunnerUnavailableError,
        IntegrityError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=200 if replay else 201)


@router.get("/executions/{execution_id}")
@router.get("/api/v1/executions/{execution_id}")
def get_one_execution(
    request: Request, user: CurrentUserDep, execution_id: UUID
) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_execution(conn, user.tenant_id, execution_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Execution not found",
        )
    return as_response(payload, status_code=200)


@router.post("/executions/{execution_id}/validations")
@router.post("/api/v1/executions/{execution_id}/validations")
def post_validations(
    request: Request,
    user: CurrentUserDep,
    execution_id: UUID,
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
            prior = find_validation_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                created = prior
                replay = True
            else:
                created = create_validation(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    execution_id=execution_id,
                    body=payload,
                    idempotency_key=key,
                    correlation_id=correlation(request),
                )
                replay = False
    except MissingExecutionError as exc:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail=str(exc),
        )
    except (
        GateError,
        ExecutionValidationError,
        IdentityUnavailableError,
        AuditUnavailableError,
        PolicyUnavailableError,
        RunnerUnavailableError,
        IntegrityError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=200 if replay else 201)
