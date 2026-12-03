"""Catalog form revision HTTP API. Tenant from the token. Not execute."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.forms.service import (
    create_revision,
    find_form_idempotency,
    get_revision,
    get_revision_by_id,
    list_revisions,
    publish_revision,
    test_revision,
)
from itsm_api.modules.forms.types import (
    AuditUnavailableError,
    FormValidationError,
    IdentityUnavailableError,
    InvalidFormError,
    TransitionError,
)
from itsm_api.modules.requests.http import as_response, correlation, error, require_idempotency
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["forms"])


def _write_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, LookupError):
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Form revision not found",
        )
    if isinstance(exc, FormValidationError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail=str(exc),
        )
    if isinstance(exc, InvalidFormError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_form",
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


@router.get("/catalog/offerings/{offering_id}/forms")
@router.get("/api/v1/catalog/offerings/{offering_id}/forms")
def get_offering_forms(request: Request, user: CurrentUserDep, offering_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = list_revisions(conn, user.tenant_id, offering_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Offering not found",
        )
    return payload


@router.post("/catalog/offerings/{offering_id}/forms")
@router.post("/api/v1/catalog/offerings/{offering_id}/forms")
def post_offering_form(
    request: Request,
    user: CurrentUserDep,
    offering_id: UUID,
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
            prior = find_form_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                loaded = get_revision_by_id(conn, user.tenant_id, prior)
                if loaded is None:
                    return error(
                        request,
                        status=409,
                        title="Conflict",
                        code="conflict",
                        detail="Idempotency key is already bound",
                    )
                return as_response(loaded, status_code=200)
            created = create_revision(
                conn,
                tenant_id=user.tenant_id,
                offering_id=offering_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
    except (
        LookupError,
        FormValidationError,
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


@router.get("/catalog/offerings/{offering_id}/forms/{revision}")
@router.get("/api/v1/catalog/offerings/{offering_id}/forms/{revision}")
def get_offering_form(
    request: Request, user: CurrentUserDep, offering_id: UUID, revision: int
) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_revision(conn, user.tenant_id, offering_id, revision)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Form revision not found",
        )
    return as_response(payload, status_code=200)


@router.post("/catalog/offerings/{offering_id}/forms/{revision}/publish")
@router.post("/api/v1/catalog/offerings/{offering_id}/forms/{revision}/publish")
def post_publish_form(
    request: Request,
    user: CurrentUserDep,
    offering_id: UUID,
    revision: int,
    body: Annotated[dict[str, Any] | None, Body()] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = publish_revision(
                conn,
                tenant_id=user.tenant_id,
                offering_id=offering_id,
                revision=revision,
                actor=user.sub,
                correlation_id=correlation(request),
            )
    except (
        LookupError,
        FormValidationError,
        TransitionError,
        IdentityUnavailableError,
        AuditUnavailableError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(updated, status_code=200)


@router.post("/catalog/offerings/{offering_id}/forms/{revision}/test")
@router.post("/api/v1/catalog/offerings/{offering_id}/forms/{revision}/test")
def post_test_form(
    request: Request,
    user: CurrentUserDep,
    offering_id: UUID,
    revision: int,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.connect() as conn:
            set_tenant_guc(conn, user.tenant_id)
            result = test_revision(
                conn,
                tenant_id=user.tenant_id,
                offering_id=offering_id,
                revision=revision,
                form_values=payload.get("form_values", payload.get("payload")),
            )
    except (LookupError, InvalidFormError, FormValidationError) as exc:
        return _write_error(request, exc)
    return result
