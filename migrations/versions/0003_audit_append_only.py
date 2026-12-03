"""Append-only audit.events with FORCE RLS and mutation trigger.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
)


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE audit.events (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            resource_type TEXT NOT NULL,
            resource_id TEXT,
            correlation_id UUID,
            occurred_at TIMESTAMPTZ NOT NULL,
            summary TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1
        )
        """
    )
    op.execute(
        "CREATE INDEX audit_events_tenant_id_idx ON audit.events (tenant_id, occurred_at, id)"
    )
    op.execute("ALTER TABLE audit.events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit.events FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON audit.events
        FOR ALL
        TO itsm_app
        USING ({RLS_USING})
        WITH CHECK ({RLS_USING})
        """
    )
    op.execute("GRANT SELECT, INSERT ON audit.events TO itsm_app")
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON audit.events FROM itsm_app")
    op.execute(
        """
        CREATE FUNCTION audit.prevent_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'audit.events is append-only'
                USING ERRCODE = '42501';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_prevent_mutation
        BEFORE UPDATE OR DELETE ON audit.events
        FOR EACH ROW
        EXECUTE FUNCTION audit.prevent_mutation()
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_prevent_truncate
        BEFORE TRUNCATE ON audit.events
        FOR EACH STATEMENT
        EXECUTE FUNCTION audit.prevent_mutation()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_prevent_truncate ON audit.events")
    op.execute("DROP TRIGGER IF EXISTS audit_prevent_mutation ON audit.events")
    op.execute("DROP FUNCTION IF EXISTS audit.prevent_mutation()")
    op.execute("DROP TABLE IF EXISTS audit.events")
