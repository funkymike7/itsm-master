"""Connector registry, lab inventory, credential refs. FORCE RLS.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-03

Credential refs store environment variable names only. No secret values.
"""

from __future__ import annotations

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
PLATFORMS = (
    "mock",
    "windows",
    "linux",
    "kubernetes",
    "aws",
    "azure",
    "gcp",
    "oci",
    "ibmi",
)
PLATFORM_LIST = ", ".join(f"'{name}'" for name in PLATFORMS)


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
        CREATE TABLE integration.connector_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE integration.target_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE integration.credential_ref_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE integration.connectors (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            platform TEXT NOT NULL,
            mode TEXT NOT NULL,
            enabled BOOLEAN NOT NULL DEFAULT true,
            capability_document JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            credential_ref_id UUID,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT integration_conn_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT integration_conn_display UNIQUE (tenant_id, display_id),
            CONSTRAINT integration_conn_platform_chk
                CHECK (platform IN ({PLATFORM_LIST})),
            CONSTRAINT integration_conn_mode_chk
                CHECK (mode IN ('mock', 'live_read'))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE integration.credential_refs (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            name TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT integration_cref_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT integration_cref_display UNIQUE (tenant_id, display_id),
            CONSTRAINT integration_cref_name UNIQUE (tenant_id, name)
        )
        """
    )
    op.execute(
        """
        ALTER TABLE integration.connectors
        ADD CONSTRAINT integration_conn_cred_fk
        FOREIGN KEY (tenant_id, credential_ref_id)
        REFERENCES integration.credential_refs (tenant_id, id)
        """
    )
    op.execute(
        """
        CREATE TABLE integration.targets (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            target_id TEXT NOT NULL,
            platform TEXT NOT NULL,
            environment TEXT NOT NULL,
            connector_id UUID NOT NULL,
            configuration_item_id UUID,
            labels JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT integration_tgt_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT integration_tgt_display UNIQUE (tenant_id, display_id),
            CONSTRAINT integration_tgt_target UNIQUE (tenant_id, target_id),
            CONSTRAINT integration_tgt_env_chk CHECK (environment = 'lab'),
            CONSTRAINT integration_tgt_connector_fk
                FOREIGN KEY (tenant_id, connector_id)
                REFERENCES integration.connectors (tenant_id, id),
            CONSTRAINT integration_tgt_ci_fk
                FOREIGN KEY (tenant_id, configuration_item_id)
                REFERENCES cmdb.items (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX integration_tgt_connector_idx
        ON integration.targets (tenant_id, connector_id, id)
        """
    )
    op.execute(
        """
        CREATE TABLE integration.connector_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            connector_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT integration_conn_idem_fk
                FOREIGN KEY (tenant_id, connector_id)
                REFERENCES integration.connectors (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE integration.target_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            target_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT integration_tgt_idem_fk
                FOREIGN KEY (tenant_id, target_id)
                REFERENCES integration.targets (tenant_id, id)
        )
        """
    )
    for table in (
        "integration.connector_counters",
        "integration.target_counters",
        "integration.credential_ref_counters",
        "integration.connectors",
        "integration.targets",
        "integration.credential_refs",
    ):
        _force_rls(table)
        op.execute(f"REVOKE DELETE ON {table} FROM itsm_app")
    _force_rls("integration.connector_idempotency_keys", writes="SELECT, INSERT")
    op.execute(
        "REVOKE UPDATE, DELETE ON integration.connector_idempotency_keys FROM itsm_app"
    )
    _force_rls("integration.target_idempotency_keys", writes="SELECT, INSERT")
    op.execute(
        "REVOKE UPDATE, DELETE ON integration.target_idempotency_keys FROM itsm_app"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS integration.target_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS integration.connector_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS integration.targets")
    op.execute(
        "ALTER TABLE integration.connectors DROP CONSTRAINT IF EXISTS integration_conn_cred_fk"
    )
    op.execute("DROP TABLE IF EXISTS integration.credential_refs")
    op.execute("DROP TABLE IF EXISTS integration.connectors")
    op.execute("DROP TABLE IF EXISTS integration.credential_ref_counters")
    op.execute("DROP TABLE IF EXISTS integration.target_counters")
    op.execute("DROP TABLE IF EXISTS integration.connector_counters")
