"""SLA calendar, policy, timer, and breach HTTP API. Tenant from the token."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Query, Request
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
    parse_page_size,
    require_idempotency,
)
from itsm_api.modules.sla.service import (
    add_policy_revision,
    breach_payload,
    calendar_payload,
    create_calendar,
    create_policy,
    evaluate_open_timers,
    find_calendar_idempotency,
    find_policy_idempotency,
    get_calendar,
    get_policy,
    list_breaches,
    list_calendars,
    list_policies,
    list_timers,
    policy_payload,
    timer_payload,
)
from itsm_api.modules.sla.types import SlaValidationError
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["sla"])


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


@router.post("/sla/calendars")
@router.post("/api/v1/sla/calendars")
def post_calendars(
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
            prior = find_calendar_idempotency(conn, user.tenant_id, key)
            created = create_calendar(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
            replay = prior is not None
    except SlaValidationError as exc:
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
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


@router.get("/sla/calendars")
@router.get("/api/v1/sla/calendars")
def get_calendars(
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
        rows = list_calendars(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [calendar_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/sla/calendars/{calendar_id}")
@router.get("/api/v1/sla/calendars/{calendar_id}")
def get_one_calendar(request: Request, user: CurrentUserDep, calendar_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_calendar(conn, user.tenant_id, calendar_id)
    if payload is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Calendar not found"
        )
    return as_response(payload, status_code=200)


@router.post("/sla/policies")
@router.post("/api/v1/sla/policies")
def post_policies(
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
            prior = find_policy_idempotency(conn, user.tenant_id, key)
            created = create_policy(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
            replay = prior is not None
    except SlaValidationError as exc:
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except LookupError:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Calendar not found"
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


@router.get("/sla/policies")
@router.get("/api/v1/sla/policies")
def get_policies(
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
        rows = list_policies(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [policy_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/sla/policies/{policy_id}")
@router.get("/api/v1/sla/policies/{policy_id}")
def get_one_policy(request: Request, user: CurrentUserDep, policy_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_policy(conn, user.tenant_id, policy_id)
    if payload is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Policy not found"
        )
    return as_response(payload, status_code=200)


@router.post("/sla/policies/{policy_id}/revisions")
@router.post("/api/v1/sla/policies/{policy_id}/revisions")
def post_policy_revision(
    request: Request,
    user: CurrentUserDep,
    policy_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = add_policy_revision(
                conn,
                tenant_id=user.tenant_id,
                policy_id=policy_id,
                actor=user.sub,
                body=payload,
                correlation_id=correlation(request),
            )
    except LookupError:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Policy not found"
        )
    except SlaValidationError as exc:
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except (AuditWriteError, OutboxWriteError):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return as_response(updated, status_code=201)


@router.get("/sla/timers")
@router.get("/api/v1/sla/timers")
def get_timers(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
    incident_id: Annotated[UUID | None, Query()] = None,
) -> Any:
    parsed = _page(request, page_cursor, page_size)
    if not isinstance(parsed, tuple):
        return parsed
    size, after = parsed
    engine = get_engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, user.tenant_id)
        evaluate_open_timers(conn, user.tenant_id)
        rows = list_timers(
            conn,
            user.tenant_id,
            after=after,
            limit=size + 1,
            incident_id=incident_id,
        )
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [timer_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/sla/breaches")
@router.get("/api/v1/sla/breaches")
def get_breaches(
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
        rows = list_breaches(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [breach_payload(row) for row in page], "next_cursor": next_cursor}
