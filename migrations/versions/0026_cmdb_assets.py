"""IT asset financial/lifecycle records. FORCE RLS. Not configuration items.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "cmdb.asset_counters",
    "cmdb.assets",
    "cmdb.asset_idempotency_keys",
)


def _force_rls(table: str, *, writes: str = "SELECT, INSERT, UPDATE, DELETE") -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON {table}
        FOR ALL
        TO itsm_app
        USING ({RLS_USING})
        WITH CHECK ({RLS_USING})
        """
    )
    op.execute(f"GRANT {writes} ON {table} TO itsm_app")
    op.execute(f"REVOKE TRUNCATE ON {table} FROM itsm_app")


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE cmdb.asset_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE cmdb.assets (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            name TEXT NOT NULL,
            asset_tag TEXT NOT NULL,
            owner TEXT,
            cost_center TEXT,
            lifecycle TEXT NOT NULL,
            configuration_item_id UUID,
            acquired_on DATE,
            warranty_until DATE,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT assets_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT assets_tenant_display UNIQUE (tenant_id, display_id),
            CONSTRAINT assets_tenant_tag UNIQUE (tenant_id, asset_tag),
            CONSTRAINT assets_lifecycle_chk CHECK (lifecycle IN (
                'ordered', 'received', 'in_use', 'in_repair', 'retired', 'disposed'
            )),
            CONSTRAINT assets_ci_fk
                FOREIGN KEY (tenant_id, configuration_item_id)
                REFERENCES cmdb.items (tenant_id, id)
        )
        """
    )
    op.execute("CREATE INDEX assets_tenant_lifecycle_idx ON cmdb.assets (tenant_id, lifecycle, id)")
    op.execute(
        """
        CREATE TABLE cmdb.asset_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            resource_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key)
        )
        """
    )
    for table in TABLES:
        _force_rls(table)


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
