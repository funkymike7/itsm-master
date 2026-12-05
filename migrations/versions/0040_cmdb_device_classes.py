"""Allow lab device classes on cmdb.items. FORCE RLS unchanged.

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-05

Tenant stays the JWT GUC. This revision does not add a table, a policy,
or a grant. OpenAPI is not part of this revision.
"""

from __future__ import annotations

from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | None = None
depends_on: str | None = None

CLASSES = (
    "business_service",
    "application_service",
    "cluster",
    "namespace",
    "workload",
    "host",
    "database",
    "network",
    "cloud_resource",
    "software",
    "linux_virtual_machine",
    "linux_container",
    "windows_virtual_machine",
    "windows_container",
    "aws_virtual_machine",
    "aws_container",
    "azure_virtual_machine",
    "azure_container",
)

PRIOR_CLASSES = CLASSES[:10]


def _check_sql(names: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{name}'" for name in names)
    return (
        "ALTER TABLE cmdb.items ADD CONSTRAINT items_ci_class_chk "
        f"CHECK (ci_class IN ({quoted}))"
    )


def upgrade() -> None:
    op.execute("ALTER TABLE cmdb.items DROP CONSTRAINT items_ci_class_chk")
    op.execute(_check_sql(CLASSES))


def downgrade() -> None:
    op.execute("ALTER TABLE cmdb.items DROP CONSTRAINT items_ci_class_chk")
    op.execute(_check_sql(PRIOR_CLASSES))
