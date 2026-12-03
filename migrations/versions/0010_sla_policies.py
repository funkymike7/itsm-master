"""SLA calendars, versioned policies, timers, append-only breaches, FORCE RLS.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "sla.calendar_counters",
    "sla.policy_counters",
    "sla.timer_counters",
    "sla.calendars",
    "sla.policies",
    "sla.policy_revisions",
    "sla.timers",
    "sla.breaches",
    "sla.idempotency_keys",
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
    op.execute("GRANT USAGE ON SCHEMA sla TO itsm_app")
    op.execute(
        """
        CREATE TABLE sla.calendar_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE sla.policy_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE sla.timer_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE sla.calendars (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            name TEXT NOT NULL,
            timezone TEXT NOT NULL,
            weekly JSONB NOT NULL DEFAULT '{}'::jsonb,
            holidays JSONB NOT NULL DEFAULT '[]'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT sla_cal_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT sla_cal_display UNIQUE (tenant_id, display_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE sla.policies (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            name TEXT NOT NULL,
            service_id TEXT,
            calendar_id UUID,
            current_revision INT NOT NULL DEFAULT 1,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT sla_pol_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT sla_pol_display UNIQUE (tenant_id, display_id),
            CONSTRAINT sla_pol_calendar_fk
                FOREIGN KEY (tenant_id, calendar_id)
                REFERENCES sla.calendars (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX sla_pol_service_idx
        ON sla.policies (tenant_id, service_id)
        WHERE service_id IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE TABLE sla.policy_revisions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            policy_id UUID NOT NULL,
            revision INT NOT NULL,
            targets JSONB NOT NULL,
            pause_rules JSONB NOT NULL,
            escalation JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT sla_rev_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT sla_rev_unique UNIQUE (tenant_id, policy_id, revision),
            CONSTRAINT sla_rev_policy_fk
                FOREIGN KEY (tenant_id, policy_id)
                REFERENCES sla.policies (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE sla.timers (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            incident_id UUID NOT NULL,
            policy_id UUID NOT NULL,
            policy_revision_id UUID NOT NULL,
            clock_type TEXT NOT NULL,
            status TEXT NOT NULL,
            target_seconds INT NOT NULL,
            elapsed_seconds INT NOT NULL DEFAULT 0,
            running_since TIMESTAMPTZ,
            due_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT sla_tmr_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT sla_tmr_display UNIQUE (tenant_id, display_id),
            CONSTRAINT sla_tmr_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id),
            CONSTRAINT sla_tmr_policy_fk
                FOREIGN KEY (tenant_id, policy_id)
                REFERENCES sla.policies (tenant_id, id),
            CONSTRAINT sla_tmr_rev_fk
                FOREIGN KEY (tenant_id, policy_revision_id)
                REFERENCES sla.policy_revisions (tenant_id, id),
            CONSTRAINT sla_tmr_clock_chk CHECK (clock_type IN ('response', 'restore')),
            CONSTRAINT sla_tmr_status_chk CHECK (status IN (
                'running', 'paused', 'met', 'breached', 'cancelled'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX sla_tmr_open_idx
        ON sla.timers (tenant_id, incident_id, clock_type)
        WHERE status IN ('running', 'paused')
        """
    )
    op.execute(
        "CREATE INDEX sla_tmr_incident_idx ON sla.timers (tenant_id, incident_id, id)"
    )
    op.execute(
        """
        CREATE TABLE sla.breaches (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            timer_id UUID NOT NULL,
            incident_id UUID NOT NULL,
            policy_revision_id UUID NOT NULL,
            clock_type TEXT NOT NULL,
            target_seconds INT NOT NULL,
            elapsed_seconds INT NOT NULL,
            breached_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT sla_br_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT sla_br_timer_unique UNIQUE (tenant_id, timer_id),
            CONSTRAINT sla_br_timer_fk
                FOREIGN KEY (tenant_id, timer_id)
                REFERENCES sla.timers (tenant_id, id)
        )
        """
    )
    op.execute(
        "CREATE INDEX sla_br_timer_idx ON sla.breaches (tenant_id, timer_id, created_at)"
    )
    op.execute(
        """
        CREATE TABLE sla.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            policy_id UUID,
            calendar_id UUID,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key)
        )
        """
    )
    for table in TABLES:
        if table in ("sla.policy_revisions", "sla.breaches"):
            _force_rls(table, writes="SELECT, INSERT")
            op.execute(f"REVOKE UPDATE, DELETE ON {table} FROM itsm_app")
        else:
            _force_rls(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS sla.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS sla.breaches")
    op.execute("DROP TABLE IF EXISTS sla.timers")
    op.execute("DROP TABLE IF EXISTS sla.policy_revisions")
    op.execute("DROP TABLE IF EXISTS sla.policies")
    op.execute("DROP TABLE IF EXISTS sla.calendars")
    op.execute("DROP TABLE IF EXISTS sla.timer_counters")
    op.execute("DROP TABLE IF EXISTS sla.policy_counters")
    op.execute("DROP TABLE IF EXISTS sla.calendar_counters")
    op.execute("REVOKE USAGE ON SCHEMA sla FROM itsm_app")
