"""Lab reports HTTP API. Not in the frozen OpenAPI contract."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.reports.service import refresh_lab_reports
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["reports-lab"])


@router.get("/reports")
@router.get("/api/v1/reports")
def get_lab_reports(
    request: Request,
    user: CurrentUserDep,
    tenant_id: str | None = Query(None),
) -> Any:
    _ = request
    _ = tenant_id  # JWT GUC only; query tenant_id is ignored
    engine = get_engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, user.tenant_id)
        return refresh_lab_reports(conn, tenant_id=user.tenant_id, actor=user.sub)
