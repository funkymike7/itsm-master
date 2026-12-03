"""Synthetic lab tenant and user identifiers (not customer data)."""

from __future__ import annotations

from uuid import UUID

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
