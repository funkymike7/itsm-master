"""GRANT reporting USAGE and dashboard snapshots. FORCE RLS.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "reporting.dashboard_snapshot_counters",
    "reporting.dashboard_snapshots",
    "reporting.dashboard_idempotency_keys",
)


def _force_rls(table: str) -> None:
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
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO itsm_app")
    op.execute(f"REVOKE TRUNCATE ON {table} FROM itsm_app")


def upgrade() -> None:
    op.execute("GRANT USAGE ON SCHEMA reporting TO itsm_app")
    op.execute(
        """
        CREATE TABLE reporting.dashboard_snapshot_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE reporting.dashboard_snapshots (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            metrics JSONB NOT NULL,
            generated_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT dashboard_snapshots_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT dashboard_snapshots_tenant_display UNIQUE (tenant_id, display_id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX dashboard_snapshots_tenant_idx
        ON reporting.dashboard_snapshots (tenant_id, created_at, id)
        """
    )
    op.execute(
        """
        CREATE TABLE reporting.dashboard_idempotency_keys (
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
    op.execute("REVOKE USAGE ON SCHEMA reporting FROM itsm_app")
