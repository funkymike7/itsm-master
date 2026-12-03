"""Change records, activities, incident links, FORCE RLS.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "change.display_counters",
    "change.changes",
    "change.activities",
    "change.idempotency_keys",
    "change.incident_links",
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
    op.execute("GRANT USAGE ON SCHEMA change TO itsm_app")
    op.execute(
        """
        CREATE TABLE change.display_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE change.changes (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            change_type TEXT NOT NULL,
            summary TEXT NOT NULL,
            description TEXT,
            state TEXT NOT NULL,
            risk TEXT NOT NULL,
            impact TEXT NOT NULL,
            urgency TEXT NOT NULL,
            change_model TEXT,
            service_id TEXT,
            affected_services JSONB NOT NULL DEFAULT '[]'::jsonb,
            affected_cis JSONB NOT NULL DEFAULT '[]'::jsonb,
            window_start TIMESTAMPTZ,
            window_end TIMESTAMPTZ,
            conflict_check_status TEXT NOT NULL DEFAULT 'not_run',
            implementation_plan TEXT,
            test_plan TEXT,
            recovery_plan TEXT,
            authorization_kind TEXT,
            authorized_by TEXT,
            authorized_at TIMESTAMPTZ,
            post_implementation_review TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT changes_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT changes_tenant_display UNIQUE (tenant_id, display_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX changes_tenant_state_idx ON change.changes (tenant_id, state, id)"
    )
    op.execute(
        """
        CREATE TABLE change.activities (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            change_id UUID NOT NULL,
            kind TEXT NOT NULL,
            visibility TEXT NOT NULL,
            body TEXT,
            actor TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            CONSTRAINT activities_change_fk
                FOREIGN KEY (tenant_id, change_id)
                REFERENCES change.changes (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX activities_change_idx
        ON change.activities (tenant_id, change_id, created_at, id)
        """
    )
    op.execute(
        """
        CREATE TABLE change.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            change_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT idempotency_change_fk
                FOREIGN KEY (tenant_id, change_id)
                REFERENCES change.changes (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE change.incident_links (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            change_id UUID NOT NULL,
            incident_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (tenant_id, change_id, incident_id),
            CONSTRAINT incident_links_change_fk
                FOREIGN KEY (tenant_id, change_id)
                REFERENCES change.changes (tenant_id, id),
            CONSTRAINT incident_links_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX change_incident_links_incident_idx
        ON change.incident_links (tenant_id, incident_id)
        """
    )
    for table in TABLES:
        _force_rls(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS change.incident_links")
    op.execute("DROP TABLE IF EXISTS change.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS change.activities")
    op.execute("DROP TABLE IF EXISTS change.changes")
    op.execute("DROP TABLE IF EXISTS change.display_counters")
    op.execute("REVOKE USAGE ON SCHEMA change FROM itsm_app")
