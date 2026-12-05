"""Event ingest HTTP API. Tenant from the token, or HMAC webhook."""

from __future__ import annotations

import json
import time
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Header, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.errors import problem_response
from itsm_api.lab import PLATFORM_ACTOR_ID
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
from itsm_api.modules.events.graph import graph_for_event
from itsm_api.modules.events.links import itsm_for_event
from itsm_api.modules.events.operator import EventVersionConflict
from itsm_api.modules.events.service import (
    apply_operator_action,
    event_payload,
    find_idempotency,
    get_event,
    ingest_batch,
    ingest_event,
    list_events,
)
from itsm_api.modules.events.types import EventValidationError
from itsm_api.modules.intelligence.common import dump_row
from itsm_api.modules.intelligence.identify import list_assessments_for_event
from itsm_api.modules.intelligence.impact import impact_for_event
from itsm_api.modules.intelligence.proposals import (
    list_feedback_for_event,
    list_proposals_for_event,
)
from itsm_api.modules.intelligence.rca import rca_for_event
from itsm_api.modules.intelligence.remediation import remediations_for_event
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
from itsm_api.modules.security.nonces import find_nonce, store_nonce, tenant_exists
from itsm_api.modules.security.ratelimit import allow as rate_allow
from itsm_api.modules.security.webhook import WebhookAuthError, hmac_secret, verify_webhook
from itsm_api.tenancy import set_tenant_guc

_INCLUDE_ALIASES = {
    "graph": "graph",
    "rca": "rca",
    "root-cause": "rca",
    "root-causes": "rca",
    "impact": "impact",
    "itsm": "itsm",
    "itsm-links": "itsm",
    "itsm-records": "itsm",
    "records": "itsm",
    "proposals": "proposals",
    "feedback": "feedback",
    "remediation": "remediation",
    "remediations": "remediation",
    "intelligence": "intelligence",
    "assessments": "intelligence",
}


def _include_tokens(include: str | None) -> set[str]:
    if not include:
        return set()
    tokens: set[str] = set()
    for part in include.split(","):
        raw = part.strip().lower().replace("_", "-")
        mapped = _INCLUDE_ALIASES.get(raw)
        if mapped:
            tokens.add(mapped)
    return tokens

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


def _webhook_auth_error(request: Request, exc: WebhookAuthError) -> Any:
    title = {
        401: "Unauthorized",
        400: "Bad Request",
        503: "Service Unavailable",
    }.get(exc.status, "Unauthorized")
    return error(
        request,
        status=exc.status,
        title=title,
        code=exc.code,
        detail=exc.detail,
    )


@router.post("/events/webhook")
@router.post("/api/v1/events/webhook")
async def post_event_webhook(request: Request) -> Any:
    raw = await request.body()
    try:
        tenant_id = verify_webhook(
            secret=hmac_secret(),
            timestamp=request.headers.get("x-itsm-timestamp") or "",
            nonce=request.headers.get("x-itsm-nonce") or "",
            tenant_id=request.headers.get("x-itsm-tenant-id") or "",
            body=raw,
            signature=request.headers.get("x-itsm-signature") or "",
            now=time.time(),
        )
    except WebhookAuthError as exc:
        return _webhook_auth_error(request, exc)
    try:
        payload = json.loads(raw.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail="Webhook body must be JSON",
        )
    if not isinstance(payload, dict):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail="Webhook body must be a JSON object",
        )
    payload.pop("tenant_id", None)
    ok, retry_after = rate_allow(str(tenant_id), "webhook", "POST")
    if not ok:
        return problem_response(
            status=429,
            title="Too Many Requests",
            code="rate_limited",
            detail="Rate limit exceeded for this tenant and subject",
            instance=request.url.path,
            correlation_id=request.headers.get("x-correlation-id"),
            headers={"Retry-After": str(retry_after)},
        )
    nonce = request.headers.get("x-itsm-nonce") or ""
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, tenant_id)
            if not tenant_exists(conn, tenant_id):
                return error(
                    request,
                    status=401,
                    title="Unauthorized",
                    code="unauthorized",
                    detail="Webhook tenant is unknown",
                )
            prior = find_nonce(conn, tenant_id, nonce)
            if prior is not None:
                existing = get_event(conn, tenant_id, prior)
                if existing is None:
                    raise EventValidationError("webhook nonce is bound to a missing event")
                return as_response(existing, status_code=200)
            created, inserted = ingest_event(
                conn,
                tenant_id=tenant_id,
                actor="webhook",
                body=payload,
                idempotency_key=nonce,
                correlation_id=correlation(request),
            )
            store_nonce(
                conn,
                tenant_id=tenant_id,
                nonce=nonce,
                event_id=UUID(created["id"]),
                actor_id=PLATFORM_ACTOR_ID,
            )
    except (EventValidationError, AuditWriteError, OutboxWriteError, IntegrityError) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=200 if not inserted else 201)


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
def get_one_event(
    request: Request,
    user: CurrentUserDep,
    event_id: UUID,
    include: str | None = Query(None),
) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_event(conn, user.tenant_id, event_id)
        tokens = _include_tokens(include)
        if payload is not None and "graph" in tokens:
            payload["graph"] = graph_for_event(conn, user.tenant_id, event_id)
        if payload is not None and "rca" in tokens:
            payload["root_cause"] = rca_for_event(conn, user.tenant_id, event_id)
        if payload is not None and "impact" in tokens:
            payload["impact"] = impact_for_event(conn, user.tenant_id, event_id)
        if payload is not None and "itsm" in tokens:
            payload["itsm_links"] = itsm_for_event(conn, user.tenant_id, event_id)
        if payload is not None and "proposals" in tokens:
            payload["proposals"] = {
                "items": list_proposals_for_event(conn, user.tenant_id, event_id),
                "unpublished_until_review": True,
            }
        if payload is not None and "feedback" in tokens:
            payload["feedback"] = list_feedback_for_event(conn, user.tenant_id, event_id)
        if payload is not None and "remediation" in tokens:
            payload["remediation"] = remediations_for_event(conn, user.tenant_id, event_id)
        if payload is not None and "intelligence" in tokens:
            payload["intelligence"] = {
                "assessments": [
                    dump_row(row)
                    for row in list_assessments_for_event(conn, user.tenant_id, event_id)
                ]
            }
    if payload is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Event not found"
        )
    return as_response(payload, status_code=200)


def _parse_if_match(value: str | None) -> int | None:
    if value is None:
        return None
    text_value = value.strip()
    if text_value.startswith("W/"):
        text_value = text_value[2:].strip()
    if text_value.startswith('"') and text_value.endswith('"') and len(text_value) >= 2:
        text_value = text_value[1:-1]
    if not text_value.isdigit():
        return None
    return int(text_value)


@router.post("/events/{event_id}/actions")
@router.post("/api/v1/events/{event_id}/actions")
def post_event_action(
    request: Request,
    user: CurrentUserDep,
    event_id: UUID,
    body: Annotated[dict[str, Any], Body()],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Any:
    """Lab operator action. Not in the frozen OpenAPI file. Owner comes from the token."""
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    payload.pop("owner", None)
    payload.pop("assignee", None)
    action = payload.get("action")
    if not isinstance(action, str) or not action.strip():
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail="action is required",
        )
    version = _parse_if_match(if_match)
    if version is None:
        return error(
            request,
            status=428,
            title="Precondition Required",
            code="if_match_required",
            detail="If-Match with the current ETag is required",
        )
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = apply_operator_action(
                conn,
                tenant_id=user.tenant_id,
                event_id=event_id,
                actor=user.sub,
                action=action.strip(),
                expected_version=version,
                correlation_id=correlation(request),
            )
    except LookupError:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Event not found"
        )
    except EventVersionConflict:
        return error(
            request,
            status=412,
            title="Precondition Failed",
            code="precondition_failed",
            detail="If-Match does not match the current record_version",
        )
    except EventValidationError as exc:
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
    return as_response(updated, status_code=200)
