"""Execution is disabled in Phase 1. No adapter, shell, or credential is reached."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from itsm_api.errors import problem_response

router = APIRouter(tags=["execution"])

DETAIL = "State-changing connectors are mocked and disabled in Phase 1."


@router.post("/executions")
@router.post("/api/v1/executions")
def create_execution(request: Request) -> Any:
    """Always 403 execution_disabled. Body is ignored and no adapter is called."""
    return problem_response(
        status=403,
        title="Execution disabled",
        code="execution_disabled",
        detail=DETAIL,
        instance=request.url.path,
        correlation_id=request.headers.get("x-correlation-id"),
    )
