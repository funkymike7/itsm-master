"""Immutable catalog form revisions. FORCE RLS. Non-executable subset.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "catalog.form_revision_counters",
    "catalog.form_revisions",
    "catalog.form_idempotency_keys",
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
        CREATE TABLE catalog.form_revision_counters (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            offering_id UUID NOT NULL,
            last_value INT NOT NULL DEFAULT 0,
            PRIMARY KEY (tenant_id, offering_id),
            CONSTRAINT form_revision_counters_offering_fk
                FOREIGN KEY (tenant_id, offering_id)
                REFERENCES catalog.offerings (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE catalog.form_revisions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            offering_id UUID NOT NULL,
            revision INT NOT NULL,
            digest_sha256 TEXT NOT NULL,
            document JSONB NOT NULL,
            lifecycle TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT form_revisions_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT form_revisions_offering_revision UNIQUE (tenant_id, offering_id, revision),
            CONSTRAINT form_revisions_lifecycle_chk CHECK (lifecycle IN (
                'draft', 'published', 'retired'
            )),
            CONSTRAINT form_revisions_revision_chk CHECK (revision >= 1),
            CONSTRAINT form_revisions_offering_fk
                FOREIGN KEY (tenant_id, offering_id)
                REFERENCES catalog.offerings (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX form_revisions_one_published
        ON catalog.form_revisions (tenant_id, offering_id)
        WHERE lifecycle = 'published'
        """
    )
    op.execute(
        """
        CREATE INDEX form_revisions_offering_idx
        ON catalog.form_revisions (tenant_id, offering_id, revision)
        """
    )
    op.execute(
        """
        CREATE TABLE catalog.form_idempotency_keys (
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
