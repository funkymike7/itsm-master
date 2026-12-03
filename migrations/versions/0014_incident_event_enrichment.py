"""Link correlation groups to incidents. Additive UUID columns. FORCE RLS.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"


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
        ALTER TABLE incident.incidents
            ADD COLUMN configuration_item_uuid UUID,
            ADD COLUMN service_uuid UUID
        """
    )
    op.execute(
        """
        ALTER TABLE events.correlation_groups
            ADD COLUMN incident_id UUID
        """
    )
    op.execute(
        """
        ALTER TABLE events.correlation_groups
            ADD CONSTRAINT events_g_incident_fk
            FOREIGN KEY (tenant_id, incident_id)
            REFERENCES incident.incidents (tenant_id, id)
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX events_g_incident_uidx
        ON events.correlation_groups (tenant_id, incident_id)
        WHERE incident_id IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE TABLE incident.event_links (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            incident_id UUID NOT NULL,
            event_id UUID NOT NULL,
            group_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (tenant_id, incident_id, event_id),
            CONSTRAINT inc_el_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id),
            CONSTRAINT inc_el_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT inc_el_group_fk
                FOREIGN KEY (tenant_id, group_id)
                REFERENCES events.correlation_groups (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX inc_el_event_uidx
        ON incident.event_links (tenant_id, event_id)
        """
    )
    _force_rls("incident.event_links")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS incident.event_links")
    op.execute(
        "ALTER TABLE events.correlation_groups DROP CONSTRAINT IF EXISTS events_g_incident_fk"
    )
    op.execute("DROP INDEX IF EXISTS events.events_g_incident_uidx")
    op.execute("ALTER TABLE events.correlation_groups DROP COLUMN IF EXISTS incident_id")
    op.execute(
        """
        ALTER TABLE incident.incidents
            DROP COLUMN IF EXISTS service_uuid,
            DROP COLUMN IF EXISTS configuration_item_uuid
        """
    )
