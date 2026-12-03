"""Webhook HMAC nonces. FORCE RLS. Phase 8 SEC-001.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TABLE = "integration.webhook_nonces"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE TABLE {TABLE} (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            nonce TEXT NOT NULL,
            event_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            CONSTRAINT webhook_nonces_tenant_nonce UNIQUE (tenant_id, nonce)
        )
        """
    )
    op.execute(f"CREATE INDEX webhook_nonces_tenant_id_idx ON {TABLE} (tenant_id)")
    op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON {TABLE}
        FOR ALL
        TO itsm_app
        USING ({RLS_USING})
        WITH CHECK ({RLS_USING})
        """
    )
    op.execute(f"GRANT SELECT, INSERT ON {TABLE} TO itsm_app")
    op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {TABLE} FROM itsm_app")


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {TABLE}")
