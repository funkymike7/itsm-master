"""Work-order HTTP API. Tenant comes from the token."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Header, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.outbox.service import OutboxWriteError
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
from itsm_api.modules.requests.service import (
    create_work_order,
    find_work_order_idempotency,
    get_work_order,
    list_work_orders,
    transition_work_order,
    update_work_order,
    work_order_payload,
)
from itsm_api.modules.requests.states import (
    RequestValidationError,
    TransitionError,
    VersionConflict,
)
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["work-orders"])


@router.post("/work-orders")
@router.post("/api/v1/work-orders")
def post_work_orders(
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
            prior = find_work_order_idempotency(conn, user.tenant_id, key)
            created = create_work_order(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
            replay = prior is not None
    except RequestValidationError as exc:
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except LookupError:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Request or predecessor not found",
        )
    except (AuditWriteError, OutboxWriteError):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    except IntegrityError:
        return error(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Idempotency key is already bound",
        )
    return as_response(created, status_code=200 if replay else 201)


@router.get("/work-orders")
@router.get("/api/v1/work-orders")
def get_work_orders(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
    request_id: Annotated[UUID | None, Query()] = None,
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
        rows = list_work_orders(
            conn,
            user.tenant_id,
            after=after,
            limit=size + 1,
            request_id=request_id,
        )
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [work_order_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/work-orders/{work_order_id}")
@router.get("/api/v1/work-orders/{work_order_id}")
def get_one_work_order(request: Request, user: CurrentUserDep, work_order_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_work_order(conn, user.tenant_id, work_order_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Work order not found",
        )
    return as_response(payload, status_code=200)


@router.patch("/work-orders/{work_order_id}")
@router.patch("/api/v1/work-orders/{work_order_id}")
def patch_work_order(
    request: Request,
    user: CurrentUserDep,
    work_order_id: UUID,
    body: Annotated[dict[str, Any], Body()],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    payload.pop("state", None)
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
            updated = update_work_order(
                conn,
                tenant_id=user.tenant_id,
                work_order_id=work_order_id,
                actor=user.sub,
                body=payload,
                expected_version=version,
                correlation_id=correlation(request),
            )
    except LookupError:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Work order not found",
        )
    except VersionConflict:
        return error(
            request,
            status=412,
            title="Precondition Failed",
            code="precondition_failed",
            detail="If-Match does not match the current record_version",
        )
    except (AuditWriteError, OutboxWriteError):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return as_response(updated, status_code=200)


@router.post("/work-orders/{work_order_id}/transitions")
@router.post("/api/v1/work-orders/{work_order_id}/transitions")
def post_work_order_transition(
    request: Request,
    user: CurrentUserDep,
    work_order_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    target = payload.get("to") or payload.get("state")
    if not isinstance(target, str) or not target.strip():
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail="to is required",
        )
    reason = payload.get("reason")
    if reason is not None:
        reason = str(reason)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = transition_work_order(
                conn,
                tenant_id=user.tenant_id,
                work_order_id=work_order_id,
                actor=user.sub,
                target=target.strip(),
                reason=reason,
                correlation_id=correlation(request),
            )
    except LookupError:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Work order not found",
        )
    except TransitionError as exc:
        return error(
            request, status=409, title="Conflict", code="invalid_transition", detail=str(exc)
        )
    except (AuditWriteError, OutboxWriteError):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return as_response(updated, status_code=200)
