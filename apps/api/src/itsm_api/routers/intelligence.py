"""Lab intelligence HTTP API. Not in the frozen OpenAPI contract."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.intelligence.common import IntelligenceValidationError, SelfApprovalError
from itsm_api.modules.intelligence.proposals import (
    approve_proposal,
    get_proposal,
    list_proposals,
    proposal_payload,
    publish_proposal,
    record_feedback,
    reject_proposal,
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
from itsm_api.modules.requests.http import as_response, error
from itsm_api.tenancy import set_tenant_guc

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
    if isinstance(exc, IntelligenceValidationError):
        status = 404 if exc.code == "not_found" else 400
        title = "Not Found" if status == 404 else "Bad Request"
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
def get_schedules(request: Request, user: CurrentUserDep) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_schedules(conn, user.tenant_id)
    return {"data": [schedule_payload(row) for row in rows]}


@router.post("/agents/schedules")
@router.post("/api/v1/agents/schedules")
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
def post_approve(request: Request, user: CurrentUserDep, proposal_id: UUID) -> Any:
    return _proposal_action(request, user, proposal_id, "approve")


@router.post("/intelligence/proposals/{proposal_id}/reject")
@router.post("/api/v1/intelligence/proposals/{proposal_id}/reject")
def post_reject(request: Request, user: CurrentUserDep, proposal_id: UUID) -> Any:
    return _proposal_action(request, user, proposal_id, "reject")


@router.post("/intelligence/proposals/{proposal_id}/publish")
@router.post("/api/v1/intelligence/proposals/{proposal_id}/publish")
def post_publish(request: Request, user: CurrentUserDep, proposal_id: UUID) -> Any:
    return _proposal_action(request, user, proposal_id, "publish")


@router.post("/intelligence/replays")
@router.post("/api/v1/intelligence/replays")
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
def get_replays(request: Request, user: CurrentUserDep) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_replays(conn, user.tenant_id)
    return {"data": rows}


@router.get("/intelligence/sources")
@router.get("/api/v1/intelligence/sources")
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
