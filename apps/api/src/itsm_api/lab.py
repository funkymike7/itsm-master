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

# Seeded Phase 4 knowledge: exact error vs weak semantic neighbor (alpha), plus beta.
KB_EXACT_ERROR_CODE = "LAB-EXACT-001"
KB_NOVEL_ERROR_CODE = "LAB-NOVEL-001"
KB_EXACT_ID = uuid5(NAMESPACE_URL, "itsm:knowledge:exact:alpha")
KB_NEIGHBOR_ID = uuid5(NAMESPACE_URL, "itsm:knowledge:neighbor:alpha")
KB_EXPIRED_ID = uuid5(NAMESPACE_URL, "itsm:knowledge:expired:alpha")
KB_BETA_ID = uuid5(NAMESPACE_URL, "itsm:knowledge:memory:beta")
KB_EXACT_DISPLAY = "KB-LAB-EXACT"
KB_NEIGHBOR_DISPLAY = "KB-LAB-NEIGHBOR"
KB_EXPIRED_DISPLAY = "KB-LAB-EXPIRED"
KB_BETA_DISPLAY = "KB-LAB-BETA"

# Seeded Phase 5 R0 lab template (read-only, inert). Same display_id per tenant.
PKG_R0_KEY = "lab.linux.workload-status"
PKG_R0_DISPLAY = "PKG-LAB-R0"
PKG_R0_TEMPLATE_DISPLAY = "TPL-LAB-R0"
PKG_R0_ID = uuid5(NAMESPACE_URL, "itsm:automation:r0:alpha")
PKG_R0_REVISION_ID = uuid5(NAMESPACE_URL, "itsm:automation:r0-rev:alpha")
PKG_R0_TEMPLATE_ID = uuid5(NAMESPACE_URL, "itsm:automation:r0-tpl:alpha")
PKG_R0_BETA_ID = uuid5(NAMESPACE_URL, "itsm:automation:r0:beta")
PKG_R0_BETA_REVISION_ID = uuid5(NAMESPACE_URL, "itsm:automation:r0-rev:beta")

# Seeded Phase 5 lab execution policy (fail closed; R0/R1 lab only).
POL_LAB_KEY = "lab.execution"
POL_LAB_DISPLAY = "POL-LAB-EXEC"
POL_LAB_ID = uuid5(NAMESPACE_URL, "itsm:policy:lab:alpha")
POL_LAB_REVISION_ID = uuid5(NAMESPACE_URL, "itsm:policy:lab-rev:alpha")
POL_LAB_BETA_ID = uuid5(NAMESPACE_URL, "itsm:policy:lab:beta")
POL_LAB_BETA_REVISION_ID = uuid5(NAMESPACE_URL, "itsm:policy:lab-rev:beta")

# Seeded Phase 7 assets (alpha only). Not configuration items.
AST_LAPTOP_ID = uuid5(NAMESPACE_URL, "itsm:asset:laptop:alpha")
AST_SPARE_ID = uuid5(NAMESPACE_URL, "itsm:asset:spare:alpha")
AST_LAPTOP_DISPLAY = "AST-LAB-LAPTOP"
AST_SPARE_DISPLAY = "AST-LAB-SPARE"
AST_LAPTOP_TAG = "LAB-TAG-LAPTOP-01"
AST_SPARE_TAG = "LAB-TAG-SPARE-01"

# Idempotent demo records for live product-UI screens (ITSM-SEED-001).
SEED_INCIDENT_KEYS = (
    "seed-inc-alpha-memory",
    "seed-inc-alpha-tls",
    "seed-inc-alpha-disk",
    "seed-inc-alpha-backup",
    "seed-inc-beta-queue",
    "seed-inc-beta-mail",
)
SEED_EVENT_KEYS = (
    "seed-evt-alpha-memory",
    "seed-evt-alpha-tls",
    "seed-evt-alpha-disk",
    "seed-evt-alpha-cleared",
    "seed-evt-alpha-warning",
    "seed-evt-beta-queue",
    "seed-evt-beta-mail",
)
SEED_OFFERING_KEYS = (
    "seed-off-alpha-monitoring",
    "seed-off-alpha-access",
    "seed-off-beta-monitoring",
)
SEED_REQUEST_KEYS = (
    "seed-req-alpha-monitoring",
    "seed-req-alpha-access",
    "seed-req-beta-monitoring",
)
SEED_CONNECTOR_KEYS = (
    "seed-con-alpha-linux",
    "seed-con-alpha-windows",
    "seed-con-alpha-k8s",
    "seed-con-beta-linux",
)
SEED_TARGET_KEYS = (
    "seed-tgt-alpha-linux",
    "seed-tgt-beta-linux",
)
SEED_WINDOW_KEY = "seed-win-alpha-slice"
