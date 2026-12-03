"""Incident HTTP API. Tenant comes from the token; body tenant_id is ignored."""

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
from itsm_api.modules.ai.investigations import (
    find_idempotency as find_investigation_idempotency,
)
from itsm_api.modules.ai.investigations import (
    get_investigation_for_incident,
    list_investigations,
    queue_investigation,
)
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.incidents.major import (
    declare_major,
    find_overlay_idempotency,
    get_major,
    list_pirs,
    list_timeline,
    record_communication,
    record_pir,
    stand_down_major,
)
from itsm_api.modules.incidents.priority import PriorityError
from itsm_api.modules.incidents.service import (
    VersionConflict,
    create_incident,
    find_by_idempotency,
    get_incident,
    list_incidents,
    to_payload,
    transition_incident,
    update_incident,
)
from itsm_api.modules.incidents.states import TransitionError
from itsm_api.modules.incidents.types import (
    AuditUnavailableError,
    IdentityUnavailableError,
    MajorConflictError,
    MajorValidationError,
)
from itsm_api.modules.outbox.service import OutboxWriteError
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["incidents"])

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def encode_cursor(incident_id: UUID) -> str:
    return base64.urlsafe_b64encode(incident_id.bytes).decode("ascii").rstrip("=")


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


def _problem(request: Request, *, status: int, title: str, code: str, detail: str):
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


@router.post("/incidents")
@router.post("/api/v1/incidents")
def post_incidents(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    _ = request.query_params.get("tenant_id")
    key = request.headers.get("idempotency-key")
    if key is None or not (8 <= len(key) <= 128):
        return _problem(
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
            created = create_incident(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=_correlation(request),
            )
            replay = prior is not None
    except PriorityError as exc:
        return _problem(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except (AuditWriteError, OutboxWriteError):
        return _problem(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    except IntegrityError:
        return _problem(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Idempotency key is already bound to another incident",
        )
    return _as_response(created, status_code=200 if replay else 201)


@router.get("/incidents")
@router.get("/api/v1/incidents")
def get_incidents(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
    state: str | None = Query(None),
) -> Any:
    _ = request.query_params.get("tenant_id")
    size = parse_page_size(page_size)
    if size is None:
        return _problem(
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
            return _problem(
                request,
                status=400,
                title="Bad Request",
                code="invalid_page_cursor",
                detail="page[cursor] is not a valid cursor",
            )
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_incidents(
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


@router.get("/incidents/{incident_id}")
@router.get("/api/v1/incidents/{incident_id}")
def get_one_incident(request: Request, user: CurrentUserDep, incident_id: UUID) -> Any:
    _ = request.query_params.get("tenant_id")
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_incident(conn, user.tenant_id, incident_id)
    if payload is None:
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Incident not found",
        )
    return _as_response(payload, status_code=200)


@router.patch("/incidents/{incident_id}")
@router.patch("/api/v1/incidents/{incident_id}")
def patch_incident(
    request: Request,
    user: CurrentUserDep,
    incident_id: UUID,
    body: Annotated[dict[str, Any], Body()],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    payload.pop("state", None)
    version = _parse_if_match(if_match)
    if version is None:
        return _problem(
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
            updated = update_incident(
                conn,
                tenant_id=user.tenant_id,
                incident_id=incident_id,
                actor=user.sub,
                body=payload,
                expected_version=version,
                correlation_id=_correlation(request),
            )
    except LookupError:
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Incident not found",
        )
    except VersionConflict:
        return _problem(
            request,
            status=412,
            title="Precondition Failed",
            code="precondition_failed",
            detail="If-Match does not match the current record_version",
        )
    except PriorityError as exc:
        return _problem(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except (AuditWriteError, OutboxWriteError):
        return _problem(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return _as_response(updated, status_code=200)


@router.post("/incidents/{incident_id}/transitions")
@router.post("/api/v1/incidents/{incident_id}/transitions")
def post_transition(
    request: Request,
    user: CurrentUserDep,
    incident_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    target = payload.get("to") or payload.get("state")
    if not isinstance(target, str) or not target.strip():
        return _problem(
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
            updated = transition_incident(
                conn,
                tenant_id=user.tenant_id,
                incident_id=incident_id,
                actor=user.sub,
                target=target.strip(),
                reason=reason,
                correlation_id=_correlation(request),
            )
    except LookupError:
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Incident not found",
        )
    except TransitionError as exc:
        return _problem(
            request,
            status=409,
            title="Conflict",
            code="invalid_transition",
            detail=str(exc),
        )
    except (AuditWriteError, OutboxWriteError):
        return _problem(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return _as_response(updated, status_code=200)


@router.post("/incidents/{incident_id}/investigations")
@router.post("/api/v1/incidents/{incident_id}/investigations")
def post_investigation(
    request: Request,
    user: CurrentUserDep,
    incident_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    _ = request.query_params.get("tenant_id")
    key = request.headers.get("idempotency-key")
    if key is None or not (8 <= len(key) <= 128):
        return _problem(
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
            prior = find_investigation_idempotency(conn, user.tenant_id, key)
            created = queue_investigation(
                conn,
                tenant_id=user.tenant_id,
                incident_id=incident_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=_correlation(request),
            )
            replay = prior is not None
    except LookupError:
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Incident not found",
        )
    except (AuditWriteError, OutboxWriteError):
        return _problem(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    except IntegrityError:
        return _problem(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Idempotency key is already bound to another investigation",
        )
    return _as_response(created, status_code=200 if replay else 202)


@router.get("/incidents/{incident_id}/investigations")
@router.get("/api/v1/incidents/{incident_id}/investigations")
def get_investigations(
    request: Request,
    user: CurrentUserDep,
    incident_id: UUID,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
) -> Any:
    _ = request.query_params.get("tenant_id")
    size = parse_page_size(page_size)
    if size is None:
        return _problem(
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
            return _problem(
                request,
                status=400,
                title="Bad Request",
                code="invalid_page_cursor",
                detail="page[cursor] is not a valid cursor",
            )
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        incident = get_incident(conn, user.tenant_id, incident_id)
        if incident is None:
            return _problem(
                request,
                status=404,
                title="Not Found",
                code="not_found",
                detail="Incident not found",
            )
        rows = list_investigations(
            conn,
            user.tenant_id,
            incident_id,
            after=after,
            limit=size + 1,
        )
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(UUID(page[-1]["id"]))
    return {"data": page, "next_cursor": next_cursor}


@router.get("/incidents/{incident_id}/investigations/{investigation_id}")
@router.get("/api/v1/incidents/{incident_id}/investigations/{investigation_id}")
def get_one_investigation(
    request: Request,
    user: CurrentUserDep,
    incident_id: UUID,
    investigation_id: UUID,
) -> Any:
    _ = request.query_params.get("tenant_id")
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_investigation_for_incident(
            conn, user.tenant_id, incident_id, investigation_id
        )
    if payload is None:
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Investigation not found",
        )
    return _as_response(payload, status_code=200)


def _overlay_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, LookupError):
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Incident not found",
        )
    if isinstance(exc, MajorValidationError):
        return _problem(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail=str(exc),
        )
    if isinstance(exc, MajorConflictError):
        return _problem(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail=str(exc),
        )
    if isinstance(exc, (IdentityUnavailableError, AuditUnavailableError)):
        return _problem(
            request,
            status=getattr(exc, "http_status", 503),
            title=getattr(exc, "title", "Service Unavailable"),
            code=getattr(exc, "code", "audit_unavailable"),
            detail=str(exc),
        )
    raise exc


def _require_idempotency(request: Request) -> str | Any:
    key = request.headers.get("idempotency-key")
    if key is None or not (8 <= len(key) <= 128):
        return _problem(
            request,
            status=400,
            title="Bad Request",
            code="missing_idempotency_key",
            detail="Idempotency-Key header is required (8-128 characters)",
        )
    return key


@router.post("/incidents/{incident_id}/major")
@router.post("/api/v1/incidents/{incident_id}/major")
def post_major(
    request: Request,
    user: CurrentUserDep,
    incident_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    key = _require_idempotency(request)
    if not isinstance(key, str):
        return key
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            prior = find_overlay_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                loaded = get_major(conn, user.tenant_id, incident_id)
                if loaded is None or loaded["major"] is None:
                    return _problem(
                        request,
                        status=409,
                        title="Conflict",
                        code="conflict",
                        detail="Idempotency key is already bound",
                    )
                overlay = dict(loaded["major"])
                overlay["priority"] = loaded["incident"]["priority"]
                overlay["state"] = loaded["incident"]["state"]
                overlay["display_id"] = loaded["incident"]["display_id"]
                return _as_response(overlay, status_code=200)
            created = declare_major(
                conn,
                tenant_id=user.tenant_id,
                incident_id=incident_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=_correlation(request),
            )
    except (
        LookupError,
        MajorValidationError,
        MajorConflictError,
        IdentityUnavailableError,
        AuditUnavailableError,
        IntegrityError,
    ) as exc:
        if isinstance(exc, IntegrityError):
            return _problem(
                request,
                status=409,
                title="Conflict",
                code="conflict",
                detail="Idempotency key or overlay is already bound",
            )
        return _overlay_error(request, exc)
    return _as_response(created, status_code=201)


@router.get("/incidents/{incident_id}/major")
@router.get("/api/v1/incidents/{incident_id}/major")
def get_major_overlay(request: Request, user: CurrentUserDep, incident_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_major(conn, user.tenant_id, incident_id)
    if payload is None:
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Incident not found",
        )
    if payload["major"] is None:
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Major overlay not found",
        )
    overlay = dict(payload["major"])
    overlay["priority"] = payload["incident"]["priority"]
    overlay["state"] = payload["incident"]["state"]
    overlay["display_id"] = payload["incident"]["display_id"]
    return _as_response(overlay, status_code=200)


@router.post("/incidents/{incident_id}/major/stand-down")
@router.post("/api/v1/incidents/{incident_id}/major/stand-down")
def post_stand_down(
    request: Request,
    user: CurrentUserDep,
    incident_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    key = _require_idempotency(request)
    if not isinstance(key, str):
        return key
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            prior = find_overlay_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                loaded = get_major(conn, user.tenant_id, incident_id)
                if loaded is None or loaded["major"] is None:
                    return _problem(
                        request,
                        status=409,
                        title="Conflict",
                        code="conflict",
                        detail="Idempotency key is already bound",
                    )
                overlay = dict(loaded["major"])
                overlay["priority"] = loaded["incident"]["priority"]
                overlay["state"] = loaded["incident"]["state"]
                overlay["display_id"] = loaded["incident"]["display_id"]
                return _as_response(overlay, status_code=200)
            updated = stand_down_major(
                conn,
                tenant_id=user.tenant_id,
                incident_id=incident_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=_correlation(request),
            )
    except (
        LookupError,
        MajorValidationError,
        MajorConflictError,
        IdentityUnavailableError,
        AuditUnavailableError,
        IntegrityError,
    ) as exc:
        if isinstance(exc, IntegrityError):
            return _problem(
                request,
                status=409,
                title="Conflict",
                code="conflict",
                detail="Idempotency key or overlay is already bound",
            )
        return _overlay_error(request, exc)
    return _as_response(updated, status_code=200)


@router.get("/incidents/{incident_id}/timeline")
@router.get("/api/v1/incidents/{incident_id}/timeline")
def get_timeline(request: Request, user: CurrentUserDep, incident_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = list_timeline(conn, user.tenant_id, incident_id)
    if payload is None:
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Incident not found",
        )
    return payload


@router.post("/incidents/{incident_id}/communications")
@router.post("/api/v1/incidents/{incident_id}/communications")
def post_communication(
    request: Request,
    user: CurrentUserDep,
    incident_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    key = _require_idempotency(request)
    if not isinstance(key, str):
        return key
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            prior = find_overlay_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                return _as_response(
                    {
                        "id": str(prior["resource_id"]),
                        "incident_id": str(incident_id),
                        "delivered": False,
                        "record_version": 1,
                    },
                    status_code=200,
                )
            created = record_communication(
                conn,
                tenant_id=user.tenant_id,
                incident_id=incident_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=_correlation(request),
            )
    except (
        LookupError,
        MajorValidationError,
        MajorConflictError,
        IdentityUnavailableError,
        AuditUnavailableError,
        IntegrityError,
    ) as exc:
        if isinstance(exc, IntegrityError):
            return _problem(
                request,
                status=409,
                title="Conflict",
                code="conflict",
                detail="Idempotency key is already bound",
            )
        return _overlay_error(request, exc)
    return _as_response(created, status_code=201)


@router.get("/incidents/{incident_id}/pir")
@router.get("/api/v1/incidents/{incident_id}/pir")
def get_pir(request: Request, user: CurrentUserDep, incident_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = list_pirs(conn, user.tenant_id, incident_id)
    if payload is None:
        return _problem(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Incident not found",
        )
    return payload


@router.post("/incidents/{incident_id}/pir")
@router.post("/api/v1/incidents/{incident_id}/pir")
def post_pir(
    request: Request,
    user: CurrentUserDep,
    incident_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    key = _require_idempotency(request)
    if not isinstance(key, str):
        return key
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            prior = find_overlay_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                listed = list_pirs(conn, user.tenant_id, incident_id)
                if listed is None:
                    return _problem(
                        request,
                        status=404,
                        title="Not Found",
                        code="not_found",
                        detail="Incident not found",
                    )
                match = next(
                    (item for item in listed["data"] if item["id"] == str(prior["resource_id"])),
                    None,
                )
                if match is None:
                    return _problem(
                        request,
                        status=409,
                        title="Conflict",
                        code="conflict",
                        detail="Idempotency key is already bound",
                    )
                return _as_response(match, status_code=200)
            created = record_pir(
                conn,
                tenant_id=user.tenant_id,
                incident_id=incident_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=_correlation(request),
            )
    except (
        LookupError,
        MajorValidationError,
        MajorConflictError,
        IdentityUnavailableError,
        AuditUnavailableError,
        IntegrityError,
    ) as exc:
        if isinstance(exc, IntegrityError):
            return _problem(
                request,
                status=409,
                title="Conflict",
                code="conflict",
                detail="Idempotency key is already bound",
            )
        return _overlay_error(request, exc)
    return _as_response(created, status_code=201)
