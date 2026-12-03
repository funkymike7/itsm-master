"""Synthetic lab tenant and user identifiers (not customer data)."""

from __future__ import annotations

from uuid import NAMESPACE_URL, UUID, uuid5

PLATFORM_ACTOR_ID = UUID("00000000-0000-4000-8000-000000000001")

TENANT_ALPHA_ID = UUID("a1fa0000-0000-4000-8000-000000000001")
TENANT_BETA_ID = UUID("b2eb0000-0000-4000-8000-000000000002")

TENANTS = (
    {
        "id": TENANT_ALPHA_ID,
        "slug": "tenant-alpha",
        "name": "Tenant Alpha",
    },
    {
        "id": TENANT_BETA_ID,
        "slug": "tenant-beta",
        "name": "Tenant Beta",
    },
)

USERS = (
    {
        "id": UUID("a1fa0000-0000-4000-8000-000000000011"),
        "tenant_id": TENANT_ALPHA_ID,
        "email": "alpha.agent@lab.itsm.local",
        "display_name": "Alpha Agent",
        "subject": "lab-alpha-agent",
    },
    {
        "id": UUID("a1fa0000-0000-4000-8000-000000000012"),
        "tenant_id": TENANT_ALPHA_ID,
        "email": "alpha.admin@lab.itsm.local",
        "display_name": "Alpha Admin",
        "subject": "lab-alpha-admin",
    },
    {
        "id": UUID("b2eb0000-0000-4000-8000-000000000021"),
        "tenant_id": TENANT_BETA_ID,
        "email": "beta.agent@lab.itsm.local",
        "display_name": "Beta Agent",
        "subject": "lab-beta-agent",
    },
)

# Seeded Phase 3 slice: business service → application service → workload (alpha).
SLICE_BUSINESS_EXTERNAL_ID = "svc-lab-slice"
SLICE_APP_EXTERNAL_ID = "svc-lab-slice-app"
SLICE_WORKLOAD_EXTERNAL_ID = "ns/lab-slice-prometheus"
SLICE_BUSINESS_ID = uuid5(NAMESPACE_URL, "itsm:cmdb:slice-biz:alpha")
SLICE_APP_ID = uuid5(NAMESPACE_URL, "itsm:cmdb:slice-app:alpha")
SLICE_WORKLOAD_ID = uuid5(NAMESPACE_URL, "itsm:cmdb:slice-wl:alpha")
SLICE_REL_APP_BIZ_ID = uuid5(NAMESPACE_URL, "itsm:cmdb:slice-rel-app-biz:alpha")
SLICE_REL_WL_PROV_ID = uuid5(NAMESPACE_URL, "itsm:cmdb:slice-rel-wl-prov:alpha")
SLICE_REL_WL_DEP_ID = uuid5(NAMESPACE_URL, "itsm:cmdb:slice-rel-wl-dep:alpha")
SLICE_CALENDAR_ID = uuid5(NAMESPACE_URL, "itsm:sla:slice-cal:alpha")
SLICE_POLICY_ID = uuid5(NAMESPACE_URL, "itsm:sla:slice-pol:alpha")
SLICE_REVISION_ID = uuid5(NAMESPACE_URL, "itsm:sla:slice-rev:alpha")
