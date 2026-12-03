"""FastAPI application. FOUND-003: OpenAPI 3.1, RFC 9457, tenant list."""

from __future__ import annotations

from fastapi import FastAPI

from itsm_api import __version__
from itsm_api.errors import attach_openapi, install_exception_handlers
from itsm_api.health import router as health_router
from itsm_api.routers.me import router as me_router
from itsm_api.routers.tenants import router as tenants_router

app = FastAPI(
    title="ITSM Master API",
    version=f"{__version__}-phase1",
    summary="Phase 1 foundation. Tenant isolation is mandatory. Execution is disabled.",
)

install_exception_handlers(app)
attach_openapi(app)
app.include_router(health_router)
app.include_router(me_router)
app.include_router(tenants_router)
