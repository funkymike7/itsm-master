"""Incident records, activities, display counters, FORCE RLS.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "incident.display_counters",
    "incident.incidents",
    "incident.activities",
    "incident.idempotency_keys",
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
    op.execute("GRANT USAGE ON SCHEMA incident TO itsm_app")
    op.execute(
        """
        CREATE TABLE incident.display_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE incident.incidents (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            source TEXT NOT NULL,
            summary TEXT NOT NULL,
            description TEXT,
            impact TEXT NOT NULL,
            urgency TEXT NOT NULL,
            priority TEXT NOT NULL,
            state TEXT NOT NULL,
            service_id TEXT,
            configuration_item_id TEXT,
            assignment_group TEXT,
            assignee TEXT,
            operational_category TEXT,
            product_category TEXT,
            pending_reason TEXT,
            resolution TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT incidents_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT incidents_tenant_display UNIQUE (tenant_id, display_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX incidents_tenant_state_idx ON incident.incidents (tenant_id, state, id)"
    )
    op.execute(
        """
        CREATE TABLE incident.activities (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            incident_id UUID NOT NULL,
            kind TEXT NOT NULL,
            visibility TEXT NOT NULL,
            body TEXT,
            actor TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            CONSTRAINT activities_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX activities_incident_idx
        ON incident.activities (tenant_id, incident_id, created_at, id)
        """
    )
    op.execute(
        """
        CREATE TABLE incident.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            incident_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT idempotency_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id)
        )
        """
    )
    for table in TABLES:
        _force_rls(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS incident.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS incident.activities")
    op.execute("DROP TABLE IF EXISTS incident.incidents")
    op.execute("DROP TABLE IF EXISTS incident.display_counters")
    op.execute("REVOKE USAGE ON SCHEMA incident FROM itsm_app")
