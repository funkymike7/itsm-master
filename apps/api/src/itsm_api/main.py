"""FastAPI application. Phase 7 overlay, assets, releases, forms, dashboards, improvement."""

from __future__ import annotations

from fastapi import FastAPI

from itsm_api import __version__
from itsm_api.errors import attach_openapi, install_exception_handlers
from itsm_api.health import router as health_router
from itsm_api.routers.ai import router as ai_router
from itsm_api.routers.approvals import router as approvals_router
from itsm_api.routers.assets import router as assets_router
from itsm_api.routers.audit import router as audit_router
from itsm_api.routers.catalog import router as catalog_router
from itsm_api.routers.changes import router as changes_router
from itsm_api.routers.cmdb import router as cmdb_router
from itsm_api.routers.cmdb import services_router
from itsm_api.routers.connectors import router as connectors_router
from itsm_api.routers.dashboards import router as dashboards_router
from itsm_api.routers.events import router as events_router
from itsm_api.routers.executions import router as executions_router
from itsm_api.routers.forms import router as forms_router
from itsm_api.routers.improvements import router as improvements_router
from itsm_api.routers.incidents import router as incidents_router
from itsm_api.routers.knowledge import router as knowledge_router
from itsm_api.routers.me import router as me_router
from itsm_api.routers.packages import router as packages_router
from itsm_api.routers.policies import router as policies_router
from itsm_api.routers.problems import router as problems_router
from itsm_api.routers.releases import router as releases_router
from itsm_api.routers.requests import router as requests_router
from itsm_api.routers.sla import router as sla_router
from itsm_api.routers.tenants import router as tenants_router
from itsm_api.routers.work_orders import router as work_orders_router

app = FastAPI(
    title="ITSM Master API",
    version=f"{__version__}-phase7",
    summary=(
        "Phase 7 major-incident overlay, IT assets, lab release records, "
        "versioned catalog forms, tenant reporting, and a continual-improvement "
        "register. Tenant isolation is mandatory. Unmanaged and live targets "
        "stay disabled. A release record is not execution authorization. A "
        "form revision is not an executable expression. Executive metrics are "
        "compute-on-read and are not Grafana. An improvement record is not "
        "ROI and is not execution authorization."
    ),
)

install_exception_handlers(app)
attach_openapi(app)
app.include_router(health_router)
app.include_router(me_router)
app.include_router(tenants_router)
app.include_router(audit_router)
app.include_router(executions_router)
app.include_router(incidents_router)
app.include_router(problems_router)
app.include_router(changes_router)
app.include_router(releases_router)
app.include_router(catalog_router)
app.include_router(forms_router)
app.include_router(dashboards_router)
app.include_router(improvements_router)
app.include_router(requests_router)
app.include_router(work_orders_router)
app.include_router(cmdb_router)
app.include_router(assets_router)
app.include_router(services_router)
app.include_router(sla_router)
app.include_router(events_router)
app.include_router(ai_router)
app.include_router(knowledge_router)
app.include_router(packages_router)
app.include_router(policies_router)
app.include_router(approvals_router)
app.include_router(connectors_router)
