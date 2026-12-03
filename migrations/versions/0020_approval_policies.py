"""Approval policy documents and immutable revisions. FORCE RLS.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-03

GRANT USAGE on schema approval. reporting stays revoked.
Policy revisions are INSERT/SELECT; UPDATE and DELETE are revoked.
"""

from __future__ import annotations

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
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
    op.execute("GRANT USAGE ON SCHEMA approval TO itsm_app")
    op.execute(
        """
        CREATE TABLE approval.policy_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE approval.policies (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            policy_key TEXT NOT NULL,
            lifecycle TEXT NOT NULL,
            current_revision_id UUID,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT approval_policies_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT approval_policies_display UNIQUE (tenant_id, display_id),
            CONSTRAINT approval_policies_key UNIQUE (tenant_id, policy_key),
            CONSTRAINT approval_policies_lifecycle_chk CHECK (lifecycle IN (
                'published'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE approval.policy_revisions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            policy_id UUID NOT NULL,
            revision INT NOT NULL,
            digest_sha256 TEXT NOT NULL,
            document JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT approval_polrev_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT approval_polrev_number UNIQUE (tenant_id, policy_id, revision),
            CONSTRAINT approval_polrev_policy_fk
                FOREIGN KEY (tenant_id, policy_id)
                REFERENCES approval.policies (tenant_id, id),
            CONSTRAINT approval_polrev_number_chk CHECK (revision >= 1),
            CONSTRAINT approval_polrev_digest_chk CHECK (
                digest_sha256 ~ '^[0-9a-f]{64}$'
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX approval_polrev_policy_idx
        ON approval.policy_revisions (tenant_id, policy_id, revision)
        """
    )
    op.execute(
        """
        CREATE TABLE approval.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            policy_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT approval_idem_policy_fk
                FOREIGN KEY (tenant_id, policy_id)
                REFERENCES approval.policies (tenant_id, id)
        )
        """
    )
    _force_rls("approval.policy_counters")
    _force_rls("approval.policies")
    _force_rls("approval.policy_revisions", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON approval.policy_revisions FROM itsm_app")
    _force_rls("approval.idempotency_keys", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON approval.idempotency_keys FROM itsm_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS approval.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS approval.policy_revisions")
    op.execute("DROP TABLE IF EXISTS approval.policies")
    op.execute("DROP TABLE IF EXISTS approval.policy_counters")
    op.execute("REVOKE USAGE ON SCHEMA approval FROM itsm_app")
