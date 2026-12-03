"""G8 execution authorization decisions. Append-only. FORCE RLS.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-03

Decisions and invalidations are INSERT/SELECT; UPDATE and DELETE are revoked.
Publication approval is not stored here.
"""

from __future__ import annotations

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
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
        CREATE TABLE approval.decision_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE approval.decisions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            action TEXT NOT NULL,
            package_id UUID NOT NULL,
            revision_id UUID NOT NULL,
            artifact_sha256 TEXT NOT NULL,
            parameter_digest TEXT NOT NULL,
            target_id TEXT NOT NULL,
            environment TEXT NOT NULL,
            policy_id UUID NOT NULL,
            policy_version INT NOT NULL,
            change_id UUID,
            solution_id UUID,
            article_id UUID,
            author_subject TEXT NOT NULL,
            reviewer_subject TEXT NOT NULL,
            reviewer_id UUID NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT approval_dec_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT approval_dec_display UNIQUE (tenant_id, display_id),
            CONSTRAINT approval_dec_action_chk CHECK (action IN (
                'authorize_execution', 'deny'
            )),
            CONSTRAINT approval_dec_env_chk CHECK (environment = 'lab'),
            CONSTRAINT approval_dec_artifact_chk CHECK (
                artifact_sha256 ~ '^[0-9a-f]{64}$'
            ),
            CONSTRAINT approval_dec_params_chk CHECK (
                parameter_digest ~ '^[0-9a-f]{64}$'
            ),
            CONSTRAINT approval_dec_policy_ver_chk CHECK (policy_version >= 1),
            CONSTRAINT approval_dec_package_fk
                FOREIGN KEY (tenant_id, package_id)
                REFERENCES automation.packages (tenant_id, id),
            CONSTRAINT approval_dec_revision_fk
                FOREIGN KEY (tenant_id, revision_id)
                REFERENCES automation.revisions (tenant_id, id),
            CONSTRAINT approval_dec_policy_fk
                FOREIGN KEY (tenant_id, policy_id)
                REFERENCES approval.policies (tenant_id, id),
            CONSTRAINT approval_dec_change_fk
                FOREIGN KEY (tenant_id, change_id)
                REFERENCES change.changes (tenant_id, id),
            CONSTRAINT approval_dec_solution_fk
                FOREIGN KEY (tenant_id, solution_id)
                REFERENCES knowledge.solutions (tenant_id, id),
            CONSTRAINT approval_dec_article_fk
                FOREIGN KEY (tenant_id, article_id)
                REFERENCES knowledge.articles (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX approval_dec_package_idx
        ON approval.decisions (tenant_id, package_id, id)
        """
    )
    op.execute(
        """
        CREATE TABLE approval.invalidations (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            decision_id UUID NOT NULL,
            reason TEXT NOT NULL,
            observed JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT approval_inv_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT approval_inv_decision_fk
                FOREIGN KEY (tenant_id, decision_id)
                REFERENCES approval.decisions (tenant_id, id),
            CONSTRAINT approval_inv_reason_chk CHECK (reason IN (
                'artifact_digest_mismatch',
                'parameter_digest_mismatch',
                'target_mismatch',
                'environment_mismatch',
                'policy_version_mismatch',
                'change_id_mismatch'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX approval_inv_decision_idx
        ON approval.invalidations (tenant_id, decision_id, created_at)
        """
    )
    op.execute(
        """
        CREATE TABLE approval.decision_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            decision_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT approval_dec_idem_fk
                FOREIGN KEY (tenant_id, decision_id)
                REFERENCES approval.decisions (tenant_id, id)
        )
        """
    )
    _force_rls("approval.decision_counters")
    _force_rls("approval.decisions", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON approval.decisions FROM itsm_app")
    _force_rls("approval.invalidations", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON approval.invalidations FROM itsm_app")
    _force_rls("approval.decision_idempotency_keys", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON approval.decision_idempotency_keys FROM itsm_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS approval.decision_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS approval.invalidations")
    op.execute("DROP TABLE IF EXISTS approval.decisions")
    op.execute("DROP TABLE IF EXISTS approval.decision_counters")
