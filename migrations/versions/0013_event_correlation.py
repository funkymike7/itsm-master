"""Correlation groups, membership, maintenance windows, FORCE RLS.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "events.group_counters",
    "events.window_counters",
    "events.correlation_groups",
    "events.group_members",
    "events.maintenance_windows",
    "events.window_idempotency_keys",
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
        ALTER TABLE events.normalized
            ADD COLUMN correlation_group_id UUID,
            ADD COLUMN suppressed BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN maintenance_window_id UUID
        """
    )
    op.execute(
        """
        CREATE TABLE events.group_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE events.window_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE events.correlation_groups (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            status TEXT NOT NULL,
            rule TEXT NOT NULL,
            flap_count INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT events_g_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT events_g_display UNIQUE (tenant_id, display_id),
            CONSTRAINT events_g_status_chk CHECK (status IN ('open', 'cleared'))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE events.group_members (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            group_id UUID NOT NULL,
            event_id UUID NOT NULL,
            added_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, group_id, event_id),
            CONSTRAINT events_gm_group_fk
                FOREIGN KEY (tenant_id, group_id)
                REFERENCES events.correlation_groups (tenant_id, id),
            CONSTRAINT events_gm_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX events_gm_event_uidx
        ON events.group_members (tenant_id, event_id)
        """
    )
    op.execute(
        """
        CREATE TABLE events.maintenance_windows (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            scope_type TEXT NOT NULL,
            scope_id TEXT NOT NULL,
            starts_at TIMESTAMPTZ NOT NULL,
            ends_at TIMESTAMPTZ NOT NULL,
            reason TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT events_w_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT events_w_display UNIQUE (tenant_id, display_id),
            CONSTRAINT events_w_scope_chk CHECK (scope_type IN ('ci', 'service')),
            CONSTRAINT events_w_range_chk CHECK (ends_at > starts_at)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE events.window_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            window_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key)
        )
        """
    )
    op.execute(
        """
        ALTER TABLE events.normalized
            ADD CONSTRAINT events_n_group_fk
            FOREIGN KEY (tenant_id, correlation_group_id)
            REFERENCES events.correlation_groups (tenant_id, id)
        """
    )
    for table in TABLES:
        _force_rls(table)


def downgrade() -> None:
    op.execute("ALTER TABLE events.normalized DROP CONSTRAINT IF EXISTS events_n_group_fk")
    op.execute("DROP TABLE IF EXISTS events.window_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS events.maintenance_windows")
    op.execute("DROP TABLE IF EXISTS events.group_members")
    op.execute("DROP TABLE IF EXISTS events.correlation_groups")
    op.execute("DROP TABLE IF EXISTS events.window_counters")
    op.execute("DROP TABLE IF EXISTS events.group_counters")
    op.execute(
        """
        ALTER TABLE events.normalized
            DROP COLUMN IF EXISTS maintenance_window_id,
            DROP COLUMN IF EXISTS suppressed,
            DROP COLUMN IF EXISTS correlation_group_id
        """
    )
