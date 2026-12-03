"""Release and deployment records. FORCE RLS. Mutated is always false.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "change.release_counters",
    "change.deployment_counters",
    "change.releases",
    "change.deployments",
    "change.release_idempotency_keys",
    "change.deployment_idempotency_keys",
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
        CREATE TABLE change.release_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE change.deployment_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE change.releases (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            summary TEXT NOT NULL,
            state TEXT NOT NULL,
            environment TEXT NOT NULL,
            change_id UUID,
            window_start TIMESTAMPTZ,
            window_end TIMESTAMPTZ,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT releases_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT releases_tenant_display UNIQUE (tenant_id, display_id),
            CONSTRAINT releases_state_chk CHECK (state IN (
                'planned', 'in_progress', 'deployed', 'failed', 'cancelled'
            )),
            CONSTRAINT releases_environment_chk CHECK (environment = 'lab'),
            CONSTRAINT releases_change_fk
                FOREIGN KEY (tenant_id, change_id)
                REFERENCES change.changes (tenant_id, id)
        )
        """
    )
    op.execute("CREATE INDEX releases_tenant_state_idx ON change.releases (tenant_id, state, id)")
    op.execute(
        """
        CREATE TABLE change.deployments (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            release_id UUID NOT NULL,
            display_id TEXT NOT NULL,
            target_ref TEXT NOT NULL,
            status TEXT NOT NULL,
            mutated BOOLEAN NOT NULL DEFAULT FALSE,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT deployments_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT deployments_tenant_display UNIQUE (tenant_id, display_id),
            CONSTRAINT deployments_release_fk
                FOREIGN KEY (tenant_id, release_id)
                REFERENCES change.releases (tenant_id, id),
            CONSTRAINT deployments_status_chk CHECK (status IN (
                'recorded', 'succeeded', 'failed'
            )),
            CONSTRAINT deployments_mutated_chk CHECK (mutated = FALSE)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX deployments_release_idx
        ON change.deployments (tenant_id, release_id, created_at, id)
        """
    )
    op.execute(
        """
        CREATE TABLE change.release_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            resource_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE change.deployment_idempotency_keys (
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
