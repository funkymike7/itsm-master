"""Event ingest HTTP API. Tenant from the token."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.events.correlate import (
    create_window,
    find_window_idempotency,
    get_group,
    get_window,
    group_payload,
    list_groups,
    list_windows,
    window_payload,
)
from itsm_api.modules.events.service import (
    event_payload,
    find_idempotency,
    get_event,
    ingest_batch,
    ingest_event,
    list_events,
)
from itsm_api.modules.events.types import EventValidationError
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

router = APIRouter(tags=["events"])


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
    if isinstance(exc, EventValidationError):
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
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
            detail="Idempotency key is already bound",
        )
    raise exc


@router.post("/events")
@router.post("/api/v1/events")
def post_event(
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
            created, inserted = ingest_event(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
            replay = prior is not None
    except (EventValidationError, AuditWriteError, OutboxWriteError, IntegrityError) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=200 if replay or not inserted else 201)


@router.post("/events/batch")
@router.post("/api/v1/events/batch")
def post_event_batch(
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
            created = ingest_batch(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                events=payload.get("events"),
                idempotency_key=key,
                correlation_id=correlation(request),
            )
            replay = prior is not None
    except (EventValidationError, AuditWriteError, OutboxWriteError, IntegrityError) as exc:
        return _write_error(request, exc)
    return JSONResponse(content={"data": created}, status_code=200 if replay else 201)


@router.post("/events/windows")
@router.post("/api/v1/events/windows")
def post_windows(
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
            prior = find_window_idempotency(conn, user.tenant_id, key)
            created = create_window(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
            replay = prior is not None
    except (EventValidationError, AuditWriteError, OutboxWriteError, IntegrityError) as exc:
        return _write_error(request, exc)
    except (ValueError, TypeError) as exc:
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    return as_response(created, status_code=200 if replay else 201)


@router.get("/events/windows")
@router.get("/api/v1/events/windows")
def get_windows(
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
        rows = list_windows(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [window_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/events/windows/{window_id}")
@router.get("/api/v1/events/windows/{window_id}")
def get_one_window(request: Request, user: CurrentUserDep, window_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_window(conn, user.tenant_id, window_id)
    if payload is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Window not found"
        )
    return as_response(payload, status_code=200)


@router.get("/events/groups")
@router.get("/api/v1/events/groups")
def get_groups(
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
        rows = list_groups(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [group_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/events/groups/{group_id}")
@router.get("/api/v1/events/groups/{group_id}")
def get_one_group(request: Request, user: CurrentUserDep, group_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_group(conn, user.tenant_id, group_id)
    if payload is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Group not found"
        )
    return as_response(payload, status_code=200)


# FastAPI matches /events/batch before /events/{event_id} when both are registered.
@router.get("/events")
@router.get("/api/v1/events")
def get_events(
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
        rows = list_events(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [event_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/events/{event_id}")
@router.get("/api/v1/events/{event_id}")
def get_one_event(request: Request, user: CurrentUserDep, event_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_event(conn, user.tenant_id, event_id)
    if payload is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Event not found"
        )
    return as_response(payload, status_code=200)
