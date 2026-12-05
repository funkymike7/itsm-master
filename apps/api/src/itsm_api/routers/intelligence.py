"""Lab intelligence HTTP API. Not in the frozen OpenAPI contract."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from inspect import signature
from typing import Annotated, Any, ParamSpec, TypeVar
from uuid import UUID

from fastapi import APIRouter, Body, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUser, CurrentUserDep
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.execution.types import GateError
from itsm_api.modules.intelligence.common import IntelligenceValidationError, SelfApprovalError
from itsm_api.modules.intelligence.flags import require_oi_enabled
from itsm_api.modules.intelligence.hardening import export_intelligence, search_definitions
from itsm_api.modules.intelligence.permissions import require_oi_permission
from itsm_api.modules.intelligence.proposals import (
    approve_proposal,
    get_proposal,
    list_proposals,
    proposal_payload,
    publish_proposal,
    record_feedback,
    reject_proposal,
)
from itsm_api.modules.intelligence.remediation import (
    bind_approval,
    evaluate_event,
    execute_bound,
    get_suggestion,
    list_suggestions,
    request_approval,
    verify_bound,
)
from itsm_api.modules.intelligence.replay import list_replays, run_replay
from itsm_api.modules.intelligence.scheduler import (
    cancel_run,
    create_schedule,
    enqueue_run,
    execute_run,
    get_run,
    get_schedule,
    list_runs,
    list_schedules,
    run_payload,
    schedule_payload,
    tick_due_schedules,
)
from itsm_api.modules.intelligence.sources import list_sources
from itsm_api.modules.outbox.service import OutboxWriteError
from itsm_api.modules.requests.http import as_response, correlation, error
from itsm_api.tenancy import set_tenant_guc

_FORBIDDEN_CODES = {
    "approval_missing",
    "approval_expired",
    "approval_invalidated",
    "parameter_digest_mismatch",
    "target_not_allowed",
    "target_mismatch",
    "auto_remediation_forbidden",
    "confidence_too_low",
    "execute_automatically_denied",
    "retry_cap",
    "self_execution_forbidden",
    "oi_forbidden",
}

_P = ParamSpec("_P")
_R = TypeVar("_R")


def _blocked(request: Request, user: CurrentUser, action: str) -> Any | None:
    try:
        require_oi_enabled()
        require_oi_permission(user.roles, action)
    except IntelligenceValidationError as exc:
        return _write_error(request, exc)
    return None


def oi_action(action: str) -> Callable[[Callable[_P, _R]], Callable[_P, _R]]:
    def decorator(func: Callable[_P, _R]) -> Callable[_P, _R]:
        @wraps(func)
        def wrapped(*args: _P.args, **kwargs: _P.kwargs) -> _R:
            request = kwargs.get("request")
            user = kwargs.get("user")
            if request is None or user is None:
                for arg in args:
                    if request is None and isinstance(arg, Request):
                        request = arg
                    elif user is None and isinstance(arg, CurrentUser):
                        user = arg
            if isinstance(request, Request) and isinstance(user, CurrentUser):
                denied = _blocked(request, user, action)
                if denied is not None:
                    return denied  # type: ignore[return-value]
            return func(*args, **kwargs)

        wrapped.__signature__ = signature(func)  # type: ignore[attr-defined]
        return wrapped  # type: ignore[return-value]

    return decorator

router = APIRouter(tags=["intelligence-lab"])


def _write_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, SelfApprovalError):
        return error(
            request,
            status=403,
            title="Forbidden",
            code=exc.code,
            detail=str(exc),
        )
    if isinstance(exc, GateError):
        return error(
            request,
            status=exc.http_status,
            title=exc.title,
            code=exc.code,
            detail=str(exc),
        )
    if isinstance(exc, IntelligenceValidationError):
        if exc.code == "not_found":
            status, title = 404, "Not Found"
        elif exc.code == "oi_disabled":
            status, title = 503, "Service Unavailable"
        elif exc.code == "duplicate_execution":
            status, title = 409, "Conflict"
        elif exc.code in _FORBIDDEN_CODES:
            status, title = 403, "Forbidden"
        else:
            status, title = 400, "Bad Request"
        return error(
            request, status=status, title=title, code=exc.code, detail=str(exc)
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
            request, status=409, title="Conflict", code="conflict", detail="conflict"
        )
    raise exc


@router.get("/agents/schedules")
@router.get("/api/v1/agents/schedules")
@oi_action("read")
def get_schedules(request: Request, user: CurrentUserDep) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_schedules(conn, user.tenant_id)
    return {"data": [schedule_payload(row) for row in rows]}


@router.post("/agents/schedules")
@router.post("/api/v1/agents/schedules")
@oi_action("write")
def post_schedule(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            created = create_schedule(
                conn, tenant_id=user.tenant_id, actor=user.sub, body=payload
            )
    except (IntelligenceValidationError, AuditWriteError, OutboxWriteError, IntegrityError) as exc:
        return _write_error(request, exc)
    return as_response(schedule_payload(created), status_code=201)


@router.get("/agents/schedules/{schedule_id}")
@router.get("/api/v1/agents/schedules/{schedule_id}")
@oi_action("read")
def get_one_schedule(request: Request, user: CurrentUserDep, schedule_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        row = get_schedule(conn, user.tenant_id, schedule_id)
    if row is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Schedule not found"
        )
    return as_response(schedule_payload(row), status_code=200)


@router.post("/agents/schedules/{schedule_id}/run")
@router.post("/api/v1/agents/schedules/{schedule_id}/run")
@oi_action("write")
def post_schedule_run(request: Request, user: CurrentUserDep, schedule_id: UUID) -> Any:
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            run = enqueue_run(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                schedule_id=schedule_id,
            )
            if run["status"] == "PENDING":
                run = execute_run(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    run_id=UUID(str(run["id"])),
                )
    except (IntelligenceValidationError, AuditWriteError, OutboxWriteError, IntegrityError) as exc:
        return _write_error(request, exc)
    return as_response(run_payload(run), status_code=202)


@router.get("/agents/runs")
@router.get("/api/v1/agents/runs")
@oi_action("read")
def get_runs(
    request: Request,
    user: CurrentUserDep,
    schedule_id: UUID | None = None,
) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_runs(conn, user.tenant_id, schedule_id=schedule_id)
    return {"data": [run_payload(row) for row in rows]}


@router.get("/agents/runs/{run_id}")
@router.get("/api/v1/agents/runs/{run_id}")
@oi_action("read")
def get_one_run(request: Request, user: CurrentUserDep, run_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        row = get_run(conn, user.tenant_id, run_id)
    if row is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Run not found"
        )
    return as_response(run_payload(row), status_code=200)


@router.post("/agents/runs/{run_id}/cancel")
@router.post("/api/v1/agents/runs/{run_id}/cancel")
@oi_action("write")
def post_cancel_run(request: Request, user: CurrentUserDep, run_id: UUID) -> Any:
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            row = cancel_run(
                conn, tenant_id=user.tenant_id, actor=user.sub, run_id=run_id
            )
    except (IntelligenceValidationError, AuditWriteError, OutboxWriteError) as exc:
        return _write_error(request, exc)
    return as_response(run_payload(row), status_code=200)


@router.post("/agents/tick")
@router.post("/api/v1/agents/tick")
@oi_action("write")
def post_tick(request: Request, user: CurrentUserDep) -> Any:
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            rows = tick_due_schedules(
                conn, tenant_id=user.tenant_id, actor=user.sub, execute=True
            )
    except (IntelligenceValidationError, AuditWriteError, OutboxWriteError, IntegrityError) as exc:
        return _write_error(request, exc)
    return {"data": [run_payload(row) for row in rows]}


@router.get("/intelligence/proposals")
@router.get("/api/v1/intelligence/proposals")
@oi_action("read")
def get_proposals(
    request: Request, user: CurrentUserDep, status: str | None = None
) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_proposals(conn, user.tenant_id, status=status)
    return {"data": [proposal_payload(row) for row in rows]}


@router.get("/intelligence/proposals/{proposal_id}")
@router.get("/api/v1/intelligence/proposals/{proposal_id}")
@oi_action("read")
def get_one_proposal(request: Request, user: CurrentUserDep, proposal_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        row = get_proposal(conn, user.tenant_id, proposal_id)
    if row is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Proposal not found"
        )
    return as_response(proposal_payload(row), status_code=200)


def _proposal_action(request: Request, user: CurrentUserDep, proposal_id: UUID, action: str) -> Any:
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            if action == "approve":
                row = approve_proposal(
                    conn, tenant_id=user.tenant_id, actor=user.sub, proposal_id=proposal_id
                )
            elif action == "reject":
                row = reject_proposal(
                    conn, tenant_id=user.tenant_id, actor=user.sub, proposal_id=proposal_id
                )
            else:
                row = publish_proposal(
                    conn, tenant_id=user.tenant_id, actor=user.sub, proposal_id=proposal_id
                )
    except (
        IntelligenceValidationError,
        SelfApprovalError,
        AuditWriteError,
        OutboxWriteError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(proposal_payload(row), status_code=200)


@router.post("/intelligence/proposals/{proposal_id}/approve")
@router.post("/api/v1/intelligence/proposals/{proposal_id}/approve")
@oi_action("approve")
def post_approve(request: Request, user: CurrentUserDep, proposal_id: UUID) -> Any:
    return _proposal_action(request, user, proposal_id, "approve")


@router.post("/intelligence/proposals/{proposal_id}/reject")
@router.post("/api/v1/intelligence/proposals/{proposal_id}/reject")
@oi_action("approve")
def post_reject(request: Request, user: CurrentUserDep, proposal_id: UUID) -> Any:
    return _proposal_action(request, user, proposal_id, "reject")


@router.post("/intelligence/proposals/{proposal_id}/publish")
@router.post("/api/v1/intelligence/proposals/{proposal_id}/publish")
@oi_action("approve")
def post_publish(request: Request, user: CurrentUserDep, proposal_id: UUID) -> Any:
    return _proposal_action(request, user, proposal_id, "publish")


@router.post("/intelligence/replays")
@router.post("/api/v1/intelligence/replays")
@oi_action("write")
def post_replay(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any] | None, Body()] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            created = run_replay(
                conn, tenant_id=user.tenant_id, actor=user.sub, body=payload
            )
    except (IntelligenceValidationError, AuditWriteError, OutboxWriteError) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=202)


@router.get("/intelligence/replays")
@router.get("/api/v1/intelligence/replays")
@oi_action("read")
def get_replays(request: Request, user: CurrentUserDep) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_replays(conn, user.tenant_id)
    return {"data": rows}


@router.get("/intelligence/sources")
@router.get("/api/v1/intelligence/sources")
@oi_action("read")
def get_sources(request: Request, user: CurrentUserDep) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_sources(conn, user.tenant_id)
    return {
        "data": [
            {
                "id": row["id"],
                "display_id": row["display_id"],
                "url": row["url"],
                "domain": row["domain"],
                "fetch_status": row["fetch_status"],
                "content_hash": row.get("content_hash"),
                "allowlisted": row["allowlisted"],
            }
            for row in rows
        ]
    }


@router.post("/events/{event_id}/feedback")
@router.post("/api/v1/events/{event_id}/feedback")
@oi_action("write")
def post_event_feedback(
    request: Request,
    user: CurrentUserDep,
    event_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    payload["event_id"] = event_id
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            created = record_feedback(
                conn, tenant_id=user.tenant_id, actor=user.sub, body=payload
            )
    except (IntelligenceValidationError, AuditWriteError, OutboxWriteError) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=201)


@router.get("/intelligence/remediations")
@router.get("/api/v1/intelligence/remediations")
@oi_action("read")
def get_remediations(
    request: Request, user: CurrentUserDep, event_id: UUID | None = None
) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_suggestions(conn, user.tenant_id, event_id=event_id)
    return {"data": rows, "mocked": True, "live_execute": False}


@router.post("/intelligence/remediations")
@router.post("/api/v1/intelligence/remediations")
@oi_action("write")
def post_remediation(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    raw_event = payload.get("event_id")
    if not raw_event:
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_intelligence",
            detail="event_id is required",
        )
    try:
        event_id = UUID(str(raw_event))
    except (ValueError, TypeError):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_intelligence",
            detail="event_id must be a UUID",
        )
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            created = evaluate_event(
                conn, tenant_id=user.tenant_id, actor=user.sub, event_id=event_id
            )
    except (IntelligenceValidationError, AuditWriteError, OutboxWriteError, IntegrityError) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=201)


@router.get("/intelligence/remediations/{suggestion_id}")
@router.get("/api/v1/intelligence/remediations/{suggestion_id}")
@oi_action("read")
def get_one_remediation(request: Request, user: CurrentUserDep, suggestion_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        row = get_suggestion(conn, user.tenant_id, suggestion_id)
    if row is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Suggestion not found",
        )
    return as_response(row, status_code=200)


@router.post("/intelligence/remediations/{suggestion_id}/request-approval")
@router.post("/api/v1/intelligence/remediations/{suggestion_id}/request-approval")
@oi_action("write")
def post_request_approval(request: Request, user: CurrentUserDep, suggestion_id: UUID) -> Any:
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            row = request_approval(
                conn, tenant_id=user.tenant_id, actor=user.sub, suggestion_id=suggestion_id
            )
    except (IntelligenceValidationError, AuditWriteError, OutboxWriteError) as exc:
        return _write_error(request, exc)
    return as_response(row, status_code=200)


@router.post("/intelligence/remediations/{suggestion_id}/bind")
@router.post("/api/v1/intelligence/remediations/{suggestion_id}/bind")
@oi_action("approve")
def post_bind(
    request: Request,
    user: CurrentUserDep,
    suggestion_id: UUID,
    body: Annotated[dict[str, Any] | None, Body()] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            row = bind_approval(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                suggestion_id=suggestion_id,
                body=payload,
            )
    except (IntelligenceValidationError, GateError, AuditWriteError, OutboxWriteError) as exc:
        return _write_error(request, exc)
    return as_response(row, status_code=200)


@router.post("/intelligence/remediations/{suggestion_id}/execute")
@router.post("/api/v1/intelligence/remediations/{suggestion_id}/execute")
@oi_action("execute")
def post_execute(
    request: Request,
    user: CurrentUserDep,
    suggestion_id: UUID,
    body: Annotated[dict[str, Any] | None, Body()] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    key = request.headers.get("idempotency-key")
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            row = execute_bound(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                suggestion_id=suggestion_id,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
    except (IntelligenceValidationError, GateError, AuditWriteError, OutboxWriteError) as exc:
        return _write_error(request, exc)
    return as_response(row, status_code=202)


@router.post("/intelligence/remediations/{suggestion_id}/verify")
@router.post("/api/v1/intelligence/remediations/{suggestion_id}/verify")
@oi_action("approve")
def post_verify(
    request: Request,
    user: CurrentUserDep,
    suggestion_id: UUID,
    body: Annotated[dict[str, Any] | None, Body()] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    key = request.headers.get("idempotency-key")
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            row = verify_bound(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                suggestion_id=suggestion_id,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
    except (IntelligenceValidationError, GateError, AuditWriteError, OutboxWriteError) as exc:
        return _write_error(request, exc)
    return as_response(row, status_code=200)


@router.get("/intelligence/definitions")
@router.get("/api/v1/intelligence/definitions")
@oi_action("read")
def get_definitions(
    request: Request,
    user: CurrentUserDep,
    q: str | None = Query(None),
) -> Any:
    engine = get_engine()
    try:
        with engine.connect() as conn:
            set_tenant_guc(conn, user.tenant_id)
            rows = search_definitions(conn, user.tenant_id, q or "")
    except IntelligenceValidationError as exc:
        return _write_error(request, exc)
    return {"data": rows, "unpublished": True, "knowledge_articles": False}


@router.get("/intelligence/export")
@router.get("/api/v1/intelligence/export")
@oi_action("export")
def get_export(request: Request, user: CurrentUserDep) -> Any:
    engine = get_engine()
    try:
        with engine.connect() as conn:
            set_tenant_guc(conn, user.tenant_id)
            payload = export_intelligence(conn, user.tenant_id)
    except IntelligenceValidationError as exc:
        return _write_error(request, exc)
    return payload

