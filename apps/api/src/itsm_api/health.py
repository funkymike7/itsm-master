"""Liveness (/health) and readiness (/ready). Canonical pair is process-root."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from itsm_api.db import get_engine

router = APIRouter()


@router.get("/health")
def get_health() -> dict[str, str]:
    """Liveness: process is up. No dependency checks."""
    return {"status": "ok"}


@router.get("/ready")
def get_ready() -> JSONResponse:
    """Readiness: PostgreSQL must accept a connection.

    Keycloak and RabbitMQ checks are added in later FOUND tasks. Until those
    services are configured, they are omitted so this probe stays honest.
    """
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            media_type="application/problem+json",
            content={
                "type": "https://itsm.local/problems/not-ready",
                "title": "Service unavailable",
                "status": 503,
                "code": "not_ready",
                "detail": "PostgreSQL is not reachable",
                "checks": {"postgres": "error"},
                "instance": "/ready",
            },
        )
    return JSONResponse(
        status_code=200,
        content={"status": "ready", "checks": {"postgres": "ok"}},
    )
