"""Bind AUTO_REMEDIATION suggestions to mocked remediation.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "intelligence.remediation_suggestions",
    "intelligence.remediation_attempts",
)

STATUSES = (
    "NOT_EVALUATED",
    "CANDIDATE",
    "AWAITING_APPROVAL",
    "APPROVED",
    "EXECUTING",
    "VERIFYING",
    "SUCCESS",
    "FAILED",
    "ROLLED_BACK",
    "REJECTED",
    "EXPIRED",
    "CANCELLED",
)

ATTEMPT_KINDS = ("EXECUTE", "VERIFY", "ROLLBACK", "BLOCKED", "DUPLICATE")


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
    status_sql = ", ".join(f"'{item}'" for item in STATUSES)
    kind_sql = ", ".join(f"'{item}'" for item in ATTEMPT_KINDS)
    op.execute(
        f"""
        CREATE TABLE intelligence.remediation_suggestions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            event_id UUID NOT NULL,
            assessment_id UUID,
            definition_id UUID,
            revision_id UUID,
            auto_remediation TEXT,
            identification_score NUMERIC(6,2),
            high_confidence BOOLEAN NOT NULL DEFAULT false,
            executable BOOLEAN NOT NULL DEFAULT false,
            status TEXT NOT NULL,
            approval_id UUID,
            execution_id UUID,
            validation_id UUID,
            package_id UUID,
            package_revision_id UUID,
            target_id TEXT,
            environment TEXT NOT NULL DEFAULT 'lab',
            parameter_digest TEXT,
            attempt_count INT NOT NULL DEFAULT 0,
            max_attempts INT NOT NULL DEFAULT 3,
            last_error_code TEXT,
            evidence JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_rsug_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_rsug_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_rsug_event UNIQUE (tenant_id, event_id),
            CONSTRAINT intelligence_rsug_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT intelligence_rsug_assess_fk
                FOREIGN KEY (tenant_id, assessment_id)
                REFERENCES intelligence.assessments (tenant_id, id),
            CONSTRAINT intelligence_rsug_def_fk
                FOREIGN KEY (tenant_id, definition_id)
                REFERENCES intelligence.definitions (tenant_id, id),
            CONSTRAINT intelligence_rsug_rev_fk
                FOREIGN KEY (tenant_id, revision_id)
                REFERENCES intelligence.definition_revisions (tenant_id, id),
            CONSTRAINT intelligence_rsug_apr_fk
                FOREIGN KEY (tenant_id, approval_id)
                REFERENCES approval.decisions (tenant_id, id),
            CONSTRAINT intelligence_rsug_exec_fk
                FOREIGN KEY (tenant_id, execution_id)
                REFERENCES automation.executions (tenant_id, id),
            CONSTRAINT intelligence_rsug_val_fk
                FOREIGN KEY (tenant_id, validation_id)
                REFERENCES automation.validations (tenant_id, id),
            CONSTRAINT intelligence_rsug_pkg_fk
                FOREIGN KEY (tenant_id, package_id)
                REFERENCES automation.packages (tenant_id, id),
            CONSTRAINT intelligence_rsug_pkgrev_fk
                FOREIGN KEY (tenant_id, package_revision_id)
                REFERENCES automation.revisions (tenant_id, id),
            CONSTRAINT intelligence_rsug_status_chk CHECK (status IN ({status_sql})),
            CONSTRAINT intelligence_rsug_auto_chk CHECK (
                auto_remediation IS NULL
                OR auto_remediation IN ('NO', 'REVIEW', 'CONDITIONAL')
            ),
            CONSTRAINT intelligence_rsug_env_chk CHECK (environment = 'lab'),
            CONSTRAINT intelligence_rsug_attempts_chk CHECK (max_attempts >= 1),
            CONSTRAINT intelligence_rsug_count_chk CHECK (attempt_count >= 0)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_rsug_status_idx
        ON intelligence.remediation_suggestions (tenant_id, status, created_at)
        """
    )
    op.execute(
        f"""
        CREATE TABLE intelligence.remediation_attempts (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            suggestion_id UUID NOT NULL,
            kind TEXT NOT NULL,
            outcome TEXT NOT NULL,
            execution_id UUID,
            validation_id UUID,
            error_code TEXT,
            detail JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_rat_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_rat_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_rat_sug_fk
                FOREIGN KEY (tenant_id, suggestion_id)
                REFERENCES intelligence.remediation_suggestions (tenant_id, id),
            CONSTRAINT intelligence_rat_kind_chk CHECK (kind IN ({kind_sql}))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_rat_sug_idx
        ON intelligence.remediation_attempts (tenant_id, suggestion_id, created_at)
        """
    )
    _force_rls("intelligence.remediation_suggestions", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.remediation_attempts", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON intelligence.remediation_attempts FROM itsm_app")
    op.execute("REVOKE DELETE ON intelligence.remediation_suggestions FROM itsm_app")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
