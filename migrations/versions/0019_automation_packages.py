"""Remediation packages, immutable revisions, templates. FORCE RLS.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-03

GRANT USAGE on schema automation only. approval/reporting stay revoked.
Revisions are INSERT/SELECT; UPDATE and DELETE are revoked.
"""

from __future__ import annotations

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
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
    op.execute("GRANT USAGE ON SCHEMA automation TO itsm_app")
    op.execute(
        """
        CREATE TABLE automation.package_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE automation.template_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE automation.packages (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            package_key TEXT NOT NULL,
            lifecycle TEXT NOT NULL,
            current_revision_id UUID,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT automation_packages_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT automation_packages_display UNIQUE (tenant_id, display_id),
            CONSTRAINT automation_packages_key UNIQUE (tenant_id, package_key),
            CONSTRAINT automation_packages_lifecycle_chk CHECK (lifecycle IN (
                'draft', 'review', 'approved_template', 'retired'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE automation.revisions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            package_id UUID NOT NULL,
            revision INT NOT NULL,
            version TEXT NOT NULL,
            digest_sha256 TEXT NOT NULL,
            digest_algorithm TEXT NOT NULL DEFAULT 'sha256',
            platform TEXT NOT NULL,
            compatibility JSONB NOT NULL DEFAULT '{}'::jsonb,
            allowed_capabilities JSONB NOT NULL DEFAULT '[]'::jsonb,
            allowed_environments JSONB NOT NULL DEFAULT '["lab"]'::jsonb,
            risk TEXT NOT NULL,
            timeout_seconds INT NOT NULL,
            concurrency INT NOT NULL,
            prerequisites JSONB NOT NULL DEFAULT '{}'::jsonb,
            validation JSONB NOT NULL DEFAULT '{}'::jsonb,
            rollback_applicability TEXT NOT NULL,
            files JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT automation_rev_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT automation_rev_number UNIQUE (tenant_id, package_id, revision),
            CONSTRAINT automation_rev_version UNIQUE (tenant_id, package_id, version),
            CONSTRAINT automation_rev_digest UNIQUE (tenant_id, digest_sha256),
            CONSTRAINT automation_rev_package_fk
                FOREIGN KEY (tenant_id, package_id)
                REFERENCES automation.packages (tenant_id, id),
            CONSTRAINT automation_rev_number_chk CHECK (revision >= 1),
            CONSTRAINT automation_rev_timeout_chk CHECK (
                timeout_seconds >= 1 AND timeout_seconds <= 3600
            ),
            CONSTRAINT automation_rev_concurrency_chk CHECK (
                concurrency >= 1 AND concurrency <= 16
            ),
            CONSTRAINT automation_rev_risk_chk CHECK (risk IN (
                'R0', 'R1', 'R2', 'R3', 'R4'
            )),
            CONSTRAINT automation_rev_rollback_chk CHECK (
                rollback_applicability IN ('not_applicable', 'applicable', 'unknown')
            ),
            CONSTRAINT automation_rev_digest_chk CHECK (
                digest_algorithm = 'sha256' AND digest_sha256 ~ '^[0-9a-f]{64}$'
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX automation_rev_package_idx
        ON automation.revisions (tenant_id, package_id, revision)
        """
    )
    op.execute(
        """
        CREATE TABLE automation.templates (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            package_id UUID NOT NULL,
            revision_id UUID NOT NULL,
            name TEXT NOT NULL,
            risk TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT automation_tpl_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT automation_tpl_display UNIQUE (tenant_id, display_id),
            CONSTRAINT automation_tpl_package UNIQUE (tenant_id, package_id),
            CONSTRAINT automation_tpl_package_fk
                FOREIGN KEY (tenant_id, package_id)
                REFERENCES automation.packages (tenant_id, id),
            CONSTRAINT automation_tpl_revision_fk
                FOREIGN KEY (tenant_id, revision_id)
                REFERENCES automation.revisions (tenant_id, id),
            CONSTRAINT automation_tpl_risk_chk CHECK (risk IN (
                'R0', 'R1', 'R2', 'R3', 'R4'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE automation.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            package_id UUID NOT NULL,
            revision_id UUID NOT NULL,
            kind TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT automation_idem_package_fk
                FOREIGN KEY (tenant_id, package_id)
                REFERENCES automation.packages (tenant_id, id),
            CONSTRAINT automation_idem_revision_fk
                FOREIGN KEY (tenant_id, revision_id)
                REFERENCES automation.revisions (tenant_id, id),
            CONSTRAINT automation_idem_kind_chk CHECK (kind IN ('package', 'revision'))
        )
        """
    )
    _force_rls("automation.package_counters")
    _force_rls("automation.template_counters")
    _force_rls("automation.packages")
    _force_rls("automation.revisions", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON automation.revisions FROM itsm_app")
    _force_rls("automation.templates")
    _force_rls("automation.idempotency_keys", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON automation.idempotency_keys FROM itsm_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS automation.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS automation.templates")
    op.execute("DROP TABLE IF EXISTS automation.revisions")
    op.execute("DROP TABLE IF EXISTS automation.packages")
    op.execute("DROP TABLE IF EXISTS automation.template_counters")
    op.execute("DROP TABLE IF EXISTS automation.package_counters")
    op.execute("REVOKE USAGE ON SCHEMA automation FROM itsm_app")
