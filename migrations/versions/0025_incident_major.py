"""Major-incident overlay, timeline, comms records, PIR. FORCE RLS.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-03

Child tables so non-major incidents stay unchanged. Communications are
records only; no SMTP/SMS/Slack send.
"""

from __future__ import annotations

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "incident.major_incidents",
    "incident.timeline_events",
    "incident.communications",
    "incident.post_incident_reviews",
    "incident.pir_counters",
    "incident.overlay_idempotency_keys",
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
        CREATE TABLE incident.major_incidents (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            incident_id UUID NOT NULL,
            commander_subject TEXT NOT NULL,
            communications_cadence TEXT NOT NULL,
            status TEXT NOT NULL,
            declared_at TIMESTAMPTZ NOT NULL,
            declared_by TEXT NOT NULL,
            stand_down_at TIMESTAMPTZ,
            stand_down_reason TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (tenant_id, incident_id),
            CONSTRAINT major_incidents_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id),
            CONSTRAINT major_incidents_status_chk
                CHECK (status IN ('declared', 'active', 'stand_down')),
            CONSTRAINT major_incidents_cadence_chk
                CHECK (communications_cadence IN ('15m', '30m', '1h', '2h', '4h'))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE incident.timeline_events (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            incident_id UUID NOT NULL,
            kind TEXT NOT NULL,
            summary TEXT NOT NULL,
            actor TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT timeline_events_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT timeline_events_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id),
            CONSTRAINT timeline_events_kind_chk
                CHECK (kind IN ('declared', 'update', 'stand_down', 'pir_opened'))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX timeline_events_incident_idx
        ON incident.timeline_events (tenant_id, incident_id, created_at, id)
        """
    )
    op.execute(
        """
        CREATE TABLE incident.communications (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            incident_id UUID NOT NULL,
            channel TEXT NOT NULL,
            audience TEXT NOT NULL,
            body TEXT NOT NULL,
            delivered BOOLEAN NOT NULL DEFAULT FALSE,
            recorded_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT communications_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT communications_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id),
            CONSTRAINT communications_channel_chk
                CHECK (channel IN (
                    'status_page', 'email', 'sms', 'slack', 'bridge', 'other'
                ))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX communications_incident_idx
        ON incident.communications (tenant_id, incident_id, recorded_at, id)
        """
    )
    op.execute(
        """
        CREATE TABLE incident.pir_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE incident.post_incident_reviews (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            incident_id UUID NOT NULL,
            display_id TEXT NOT NULL,
            summary TEXT NOT NULL,
            what_happened TEXT,
            contributing_factors TEXT,
            follow_ups TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT pir_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT pir_tenant_display UNIQUE (tenant_id, display_id),
            CONSTRAINT pir_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX pir_incident_idx
        ON incident.post_incident_reviews (tenant_id, incident_id, created_at, id)
        """
    )
    op.execute(
        """
        CREATE TABLE incident.overlay_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            kind TEXT NOT NULL,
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
