"""FastAPI application. FOUND-001: health/ready only; no execution routes."""

from __future__ import annotations

from fastapi import FastAPI

from itsm_api import __version__
from itsm_api.health import router as health_router

app = FastAPI(
    title="ITSM Master API",
    version=f"{__version__}-phase1",
    summary="Phase 1 foundation. Tenant isolation is mandatory. Execution is disabled.",
)

app.include_router(health_router)
