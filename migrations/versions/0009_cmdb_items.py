"""CMDB items, relationships, history, FORCE RLS.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "cmdb.display_counters",
    "cmdb.relationship_counters",
    "cmdb.items",
    "cmdb.relationships",
    "cmdb.relationship_history",
    "cmdb.idempotency_keys",
    "cmdb.relationship_idempotency_keys",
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
    op.execute("GRANT USAGE ON SCHEMA cmdb TO itsm_app")
    op.execute(
        """
        CREATE TABLE cmdb.display_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE cmdb.relationship_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE cmdb.items (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            name TEXT NOT NULL,
            ci_class TEXT NOT NULL,
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            environment TEXT,
            owner TEXT,
            lifecycle TEXT NOT NULL,
            version TEXT,
            last_seen TIMESTAMPTZ,
            confidence NUMERIC(4, 3) NOT NULL DEFAULT 1,
            reconciliation_status TEXT NOT NULL,
            attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT items_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT items_tenant_display UNIQUE (tenant_id, display_id),
            CONSTRAINT items_source_external UNIQUE (tenant_id, source, external_id),
            CONSTRAINT items_ci_class_chk CHECK (ci_class IN (
                'business_service', 'application_service', 'cluster', 'namespace',
                'workload', 'host', 'database', 'network', 'cloud_resource', 'software'
            )),
            CONSTRAINT items_lifecycle_chk CHECK (lifecycle IN (
                'ordered', 'in_service', 'retired', 'stale'
            )),
            CONSTRAINT items_reconciliation_chk CHECK (reconciliation_status IN (
                'ok', 'conflict', 'stale'
            ))
        )
        """
    )
    op.execute(
        "CREATE INDEX items_tenant_class_idx ON cmdb.items (tenant_id, ci_class, id)"
    )
    op.execute(
        """
        CREATE TABLE cmdb.relationships (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            from_item_id UUID NOT NULL,
            to_item_id UUID NOT NULL,
            rel_type TEXT NOT NULL,
            source TEXT,
            ended_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT rel_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT rel_tenant_display UNIQUE (tenant_id, display_id),
            CONSTRAINT rel_from_fk
                FOREIGN KEY (tenant_id, from_item_id)
                REFERENCES cmdb.items (tenant_id, id),
            CONSTRAINT rel_to_fk
                FOREIGN KEY (tenant_id, to_item_id)
                REFERENCES cmdb.items (tenant_id, id),
            CONSTRAINT rel_type_chk CHECK (rel_type IN (
                'depends_on', 'runs_on', 'hosted_by', 'connects_to',
                'contains', 'managed_by', 'provides_service'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX rel_active_edge_idx
        ON cmdb.relationships (tenant_id, from_item_id, to_item_id, rel_type)
        WHERE ended_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX rel_from_idx
        ON cmdb.relationships (tenant_id, from_item_id, rel_type)
        """
    )
    op.execute(
        """
        CREATE INDEX rel_to_idx
        ON cmdb.relationships (tenant_id, to_item_id, rel_type)
        """
    )
    op.execute(
        """
        CREATE TABLE cmdb.relationship_history (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            relationship_id UUID NOT NULL,
            from_item_id UUID NOT NULL,
            to_item_id UUID NOT NULL,
            rel_type TEXT NOT NULL,
            source TEXT,
            valid_from TIMESTAMPTZ NOT NULL,
            valid_to TIMESTAMPTZ,
            recorded_at TIMESTAMPTZ NOT NULL,
            recorded_by UUID NOT NULL,
            PRIMARY KEY (id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX rel_history_rel_idx
        ON cmdb.relationship_history (tenant_id, relationship_id, recorded_at)
        """
    )
    op.execute(
        """
        CREATE TABLE cmdb.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            item_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT cmdb_idempotency_item_fk
                FOREIGN KEY (tenant_id, item_id)
                REFERENCES cmdb.items (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE cmdb.relationship_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            relationship_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT cmdb_rel_idempotency_fk
                FOREIGN KEY (tenant_id, relationship_id)
                REFERENCES cmdb.relationships (tenant_id, id)
        )
        """
    )
    for table in TABLES:
        if table == "cmdb.relationship_history":
            _force_rls(table, writes="SELECT, INSERT")
            op.execute(f"REVOKE UPDATE, DELETE ON {table} FROM itsm_app")
        else:
            _force_rls(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS cmdb.relationship_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS cmdb.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS cmdb.relationship_history")
    op.execute("DROP TABLE IF EXISTS cmdb.relationships")
    op.execute("DROP TABLE IF EXISTS cmdb.items")
    op.execute("DROP TABLE IF EXISTS cmdb.relationship_counters")
    op.execute("DROP TABLE IF EXISTS cmdb.display_counters")
    op.execute("REVOKE USAGE ON SCHEMA cmdb FROM itsm_app")
