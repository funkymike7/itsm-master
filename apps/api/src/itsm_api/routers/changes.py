"""Change HTTP API. Tenant comes from the token; body tenant_id is ignored."""

from __future__ import annotations

import base64
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Header, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.errors import problem_response
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.changes.service import (
    DuplicateLinkError,
    VersionConflict,
    create_change,
    find_by_idempotency,
    get_change,
    link_incident,
    list_changes,
    to_payload,
    transition_change,
    update_change,
)
from itsm_api.modules.changes.states import ChangeValidationError, TransitionError
from itsm_api.modules.outbox.service import OutboxWriteError
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["changes"])

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def encode_cursor(change_id: UUID) -> str:
    return base64.urlsafe_b64encode(change_id.bytes).decode("ascii").rstrip("=")


def decode_cursor(raw: str) -> UUID | None:
    try:
        padded = raw + "=" * ((4 - len(raw) % 4) % 4)
        return UUID(bytes=base64.urlsafe_b64decode(padded.encode("ascii")))
    except (ValueError, TypeError):
        return None


def parse_page_size(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return DEFAULT_PAGE_SIZE
    try:
        value = int(raw)
    except ValueError:
        return None
    if value < 1 or value > MAX_PAGE_SIZE:
        return None
    return value


def _correlation(request: Request) -> UUID | None:
    raw = request.headers.get("x-correlation-id")
    if not raw:
        return None
    try:
        return UUID(raw)
    except ValueError:
        return None


def _error(request: Request, *, status: int, title: str, code: str, detail: str):
    return problem_response(
        status=status,
        title=title,
        code=code,
        detail=detail,
        instance=request.url.path,
        correlation_id=request.headers.get("x-correlation-id"),
    )


def _parse_if_match(raw: str | None) -> int | None:
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    if value.startswith("W/"):
        value = value[2:].strip()
    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
    try:
        return int(value)
    except ValueError:
        return None


def _as_response(payload: dict[str, Any], *, status_code: int) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=payload,
        headers={"ETag": f'"{payload["record_version"]}"'},
    )


@router.post("/changes")
@router.post("/api/v1/changes")
def post_changes(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    _ = request.query_params.get("tenant_id")
    key = request.headers.get("idempotency-key")
    if key is None or not (8 <= len(key) <= 128):
        return _error(
            request,
            status=400,
            title="Bad Request",
            code="missing_idempotency_key",
            detail="Idempotency-Key header is required (8-128 characters)",
        )
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            prior = find_by_idempotency(conn, user.tenant_id, key)
            created = create_change(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=_correlation(request),
            )
            replay = prior is not None
    except ChangeValidationError as exc:
        return _error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except LookupError:
        return _error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Linked incident not found",
        )
    except (AuditWriteError, OutboxWriteError):
        return _error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    except IntegrityError:
        return _error(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Idempotency key is already bound to another change",
        )
    return _as_response(created, status_code=200 if replay else 201)


@router.get("/changes")
@router.get("/api/v1/changes")
def get_changes(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
    state: str | None = Query(None),
) -> Any:
    _ = request.query_params.get("tenant_id")
    size = parse_page_size(page_size)
    if size is None:
        return _error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_page_size",
            detail=f"page[size] must be an integer from 1 to {MAX_PAGE_SIZE}",
        )
    after = None
    if page_cursor:
        after = decode_cursor(page_cursor)
        if after is None:
            return _error(
                request,
                status=400,
                title="Bad Request",
                code="invalid_page_cursor",
                detail="page[cursor] is not a valid cursor",
            )
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_changes(
            conn,
            user.tenant_id,
            after=after,
            limit=size + 1,
            state=state,
        )
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [to_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/changes/{change_id}")
@router.get("/api/v1/changes/{change_id}")
def get_one_change(request: Request, user: CurrentUserDep, change_id: UUID) -> Any:
    _ = request.query_params.get("tenant_id")
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_change(conn, user.tenant_id, change_id)
    if payload is None:
        return _error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Change not found",
        )
    return _as_response(payload, status_code=200)


@router.patch("/changes/{change_id}")
@router.patch("/api/v1/changes/{change_id}")
def patch_change(
    request: Request,
    user: CurrentUserDep,
    change_id: UUID,
    body: Annotated[dict[str, Any], Body()],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    payload.pop("state", None)
    payload.pop("change_type", None)
    version = _parse_if_match(if_match)
    if version is None:
        return _error(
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
            updated = update_change(
                conn,
                tenant_id=user.tenant_id,
                change_id=change_id,
                actor=user.sub,
                body=payload,
                expected_version=version,
                correlation_id=_correlation(request),
            )
    except LookupError:
        return _error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Change not found",
        )
    except VersionConflict:
        return _error(
            request,
            status=412,
            title="Precondition Failed",
            code="precondition_failed",
            detail="If-Match does not match the current record_version",
        )
    except ChangeValidationError as exc:
        return _error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except (AuditWriteError, OutboxWriteError):
        return _error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return _as_response(updated, status_code=200)


@router.post("/changes/{change_id}/transitions")
@router.post("/api/v1/changes/{change_id}/transitions")
def post_transition(
    request: Request,
    user: CurrentUserDep,
    change_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    target = payload.get("to") or payload.get("state")
    if not isinstance(target, str) or not target.strip():
        return _error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail="to is required",
        )
    reason = payload.get("reason")
    if reason is not None:
        reason = str(reason)
    review = payload.get("post_implementation_review") or payload.get("review")
    if review is not None:
        review = str(review)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = transition_change(
                conn,
                tenant_id=user.tenant_id,
                change_id=change_id,
                actor=user.sub,
                target=target.strip(),
                reason=reason,
                review=review,
                correlation_id=_correlation(request),
            )
    except LookupError:
        return _error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Change not found",
        )
    except TransitionError as exc:
        return _error(
            request,
            status=409,
            title="Conflict",
            code="invalid_transition",
            detail=str(exc),
        )
    except (AuditWriteError, OutboxWriteError):
        return _error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return _as_response(updated, status_code=200)


@router.post("/changes/{change_id}/incidents")
@router.post("/api/v1/changes/{change_id}/incidents")
def post_link_incident(
    request: Request,
    user: CurrentUserDep,
    change_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    raw = payload.get("incident_id")
    try:
        incident_id = UUID(str(raw))
    except (ValueError, TypeError):
        return _error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail="incident_id is required",
        )
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = link_incident(
                conn,
                tenant_id=user.tenant_id,
                change_id=change_id,
                incident_id=incident_id,
                actor=user.sub,
                correlation_id=_correlation(request),
            )
    except LookupError:
        return _error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Change or incident not found",
        )
    except DuplicateLinkError:
        return _error(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Incident is already linked to this change",
        )
    except (AuditWriteError, OutboxWriteError):
        return _error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return _as_response(updated, status_code=200)
