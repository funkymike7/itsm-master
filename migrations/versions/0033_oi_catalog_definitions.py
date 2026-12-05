"""Unpublished OI definitions. FORCE RLS. Not knowledge articles.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "intelligence.import_batches",
    "intelligence.import_quarantine",
    "intelligence.definitions",
    "intelligence.definition_revisions",
)


def _force_rls(table: str, *, writes: str) -> None:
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
    op.execute("CREATE SCHEMA IF NOT EXISTS intelligence AUTHORIZATION itsm_migrator")
    op.execute("REVOKE ALL ON SCHEMA intelligence FROM PUBLIC")
    op.execute("REVOKE ALL ON SCHEMA intelligence FROM itsm_app")
    op.execute("GRANT USAGE ON SCHEMA intelligence TO itsm_app")
    op.execute(
        """
        CREATE TABLE intelligence.import_batches (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            source_file TEXT NOT NULL,
            file_hash TEXT NOT NULL,
            accepted INT NOT NULL,
            quarantined INT NOT NULL,
            dry_run BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_batches_tenant_id UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.import_quarantine (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            batch_id UUID NOT NULL,
            source_file TEXT NOT NULL,
            line_number INT NOT NULL,
            reason TEXT NOT NULL,
            raw_line TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_quarantine_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_quarantine_batch_fk
                FOREIGN KEY (tenant_id, batch_id)
                REFERENCES intelligence.import_batches (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.definitions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            source_file TEXT NOT NULL,
            row_hash TEXT NOT NULL,
            family TEXT NOT NULL,
            product_label TEXT NOT NULL,
            lifecycle TEXT NOT NULL,
            current_revision_id UUID,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_def_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_def_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_def_row UNIQUE (tenant_id, source_file, row_hash),
            CONSTRAINT intelligence_def_lifecycle_chk CHECK (lifecycle IN (
                'draft', 'published', 'retired'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.definition_revisions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            definition_id UUID NOT NULL,
            revision INT NOT NULL,
            error_code TEXT NOT NULL,
            message_pattern TEXT NOT NULL,
            category TEXT NOT NULL,
            suggested_severity TEXT NOT NULL,
            probable_cause TEXT NOT NULL,
            recommended_action TEXT NOT NULL,
            auto_remediation TEXT NOT NULL,
            raw_fields JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_rev_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_rev_number UNIQUE (tenant_id, definition_id, revision),
            CONSTRAINT intelligence_rev_def_fk
                FOREIGN KEY (tenant_id, definition_id)
                REFERENCES intelligence.definitions (tenant_id, id),
            CONSTRAINT intelligence_rev_number_chk CHECK (revision >= 1),
            CONSTRAINT intelligence_rev_severity_chk CHECK (suggested_severity IN (
                'info', 'major', 'warning', 'critical'
            )),
            CONSTRAINT intelligence_rev_auto_chk CHECK (auto_remediation IN (
                'NO', 'REVIEW', 'CONDITIONAL'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_def_family_idx
        ON intelligence.definitions (tenant_id, family)
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_rev_error_idx
        ON intelligence.definition_revisions (tenant_id, error_code)
        """
    )
    _force_rls("intelligence.import_batches", writes="SELECT, INSERT")
    _force_rls("intelligence.import_quarantine", writes="SELECT, INSERT")
    _force_rls("intelligence.definitions", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.definition_revisions", writes="SELECT, INSERT")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
    op.execute("DROP SCHEMA IF EXISTS intelligence CASCADE")
