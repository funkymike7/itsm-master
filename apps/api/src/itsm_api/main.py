"""FastAPI application. FOUND-002: health/ready plus /me. No execution routes."""

from __future__ import annotations

from fastapi import FastAPI

from itsm_api import __version__
from itsm_api.health import router as health_router
from itsm_api.routers.me import router as me_router

app = FastAPI(
    title="ITSM Master API",
    version=f"{__version__}-phase1",
    summary="Phase 1 foundation. Tenant isolation is mandatory. Execution is disabled.",
)

app.include_router(health_router)
app.include_router(me_router)
