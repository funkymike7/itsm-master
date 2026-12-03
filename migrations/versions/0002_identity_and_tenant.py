"""Tenant root, settings, identity projections, and FORCE RLS.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None

TENANT_TABLES = (
    "tenant.tenants",
    "tenant.settings",
    "identity.users",
)

RLS_USING = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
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
    # TRUNCATE is not subject to RLS; never grant it to the app role.
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO itsm_app")
    op.execute(f"REVOKE TRUNCATE ON {table} FROM itsm_app")


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE tenant.tenants (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL,
            slug TEXT NOT NULL,
            name TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            CONSTRAINT tenants_tenant_id_matches_id CHECK (tenant_id = id),
            CONSTRAINT tenants_slug_key UNIQUE (slug),
            CONSTRAINT tenants_display UNIQUE (tenant_id, slug)
        )
        """
    )
    op.execute(
        """
        ALTER TABLE tenant.tenants
            ADD CONSTRAINT tenants_tenant_id_fkey
            FOREIGN KEY (tenant_id) REFERENCES tenant.tenants (id)
        """
    )
    op.execute("CREATE INDEX tenants_tenant_id_idx ON tenant.tenants (tenant_id)")

    op.execute(
        """
        CREATE TABLE tenant.settings (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            value_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            CONSTRAINT settings_tenant_key UNIQUE (tenant_id, key)
        )
        """
    )
    op.execute("CREATE INDEX settings_tenant_id_idx ON tenant.settings (tenant_id)")

    op.execute(
        """
        CREATE TABLE identity.users (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            email TEXT NOT NULL,
            display_name TEXT NOT NULL,
            subject TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            CONSTRAINT users_tenant_email UNIQUE (tenant_id, email),
            CONSTRAINT users_tenant_subject UNIQUE (tenant_id, subject)
        )
        """
    )
    op.execute("CREATE INDEX users_tenant_id_idx ON identity.users (tenant_id)")

    for table in TENANT_TABLES:
        _force_rls(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS identity.users")
    op.execute("DROP TABLE IF EXISTS tenant.settings")
    op.execute("DROP TABLE IF EXISTS tenant.tenants")
