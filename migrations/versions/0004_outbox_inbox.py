"""Transactional outbox and inbox. Unique (tenant_id, event_id).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
)
TABLES = ("integration.outbox", "integration.inbox")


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
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON {table} TO itsm_app")
    op.execute(f"REVOKE DELETE, TRUNCATE ON {table} FROM itsm_app")


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE integration.outbox (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            event_id UUID NOT NULL,
            event_type TEXT NOT NULL,
            payload JSONB NOT NULL,
            published_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            CONSTRAINT outbox_tenant_event UNIQUE (tenant_id, event_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX outbox_unpublished_idx ON integration.outbox (created_at) "
        "WHERE published_at IS NULL"
    )
    op.execute("CREATE INDEX outbox_tenant_id_idx ON integration.outbox (tenant_id)")

    op.execute(
        """
        CREATE TABLE integration.inbox (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            event_id UUID NOT NULL,
            event_type TEXT NOT NULL,
            payload JSONB NOT NULL,
            processed_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            CONSTRAINT inbox_tenant_event UNIQUE (tenant_id, event_id)
        )
        """
    )
    op.execute("CREATE INDEX inbox_tenant_id_idx ON integration.inbox (tenant_id)")

    for table in TABLES:
        _force_rls(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS integration.inbox")
    op.execute("DROP TABLE IF EXISTS integration.outbox")
