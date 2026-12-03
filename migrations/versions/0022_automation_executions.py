"""Gated lab mock executions. FORCE RLS.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-03

Executions reference a package revision and G8 decision. State may UPDATE.
TRUNCATE and DELETE stay revoked.
"""

from __future__ import annotations

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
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
        CREATE TABLE automation.execution_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE automation.executions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            package_id UUID NOT NULL,
            revision_id UUID NOT NULL,
            approval_id UUID NOT NULL,
            incident_id UUID,
            capability TEXT NOT NULL,
            target_id TEXT NOT NULL,
            environment TEXT NOT NULL,
            parameter_digest TEXT NOT NULL,
            artifact_sha256 TEXT NOT NULL,
            policy_version INT NOT NULL,
            risk TEXT NOT NULL,
            state TEXT NOT NULL,
            evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
            error_code TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT automation_exec_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT automation_exec_display UNIQUE (tenant_id, display_id),
            CONSTRAINT automation_exec_state_chk CHECK (state IN (
                'queued', 'started', 'completed', 'failed', 'denied', 'cancelled'
            )),
            CONSTRAINT automation_exec_env_chk CHECK (environment = 'lab'),
            CONSTRAINT automation_exec_risk_chk CHECK (risk IN (
                'R0', 'R1', 'R2', 'R3', 'R4'
            )),
            CONSTRAINT automation_exec_artifact_chk CHECK (
                artifact_sha256 ~ '^[0-9a-f]{64}$'
            ),
            CONSTRAINT automation_exec_params_chk CHECK (
                parameter_digest ~ '^[0-9a-f]{64}$'
            ),
            CONSTRAINT automation_exec_package_fk
                FOREIGN KEY (tenant_id, package_id)
                REFERENCES automation.packages (tenant_id, id),
            CONSTRAINT automation_exec_revision_fk
                FOREIGN KEY (tenant_id, revision_id)
                REFERENCES automation.revisions (tenant_id, id),
            CONSTRAINT automation_exec_approval_fk
                FOREIGN KEY (tenant_id, approval_id)
                REFERENCES approval.decisions (tenant_id, id),
            CONSTRAINT automation_exec_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX automation_exec_approval_idx
        ON automation.executions (tenant_id, approval_id, id)
        """
    )
    op.execute(
        """
        CREATE TABLE automation.execution_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            execution_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT automation_exec_idem_fk
                FOREIGN KEY (tenant_id, execution_id)
                REFERENCES automation.executions (tenant_id, id)
        )
        """
    )
    _force_rls("automation.execution_counters")
    _force_rls("automation.executions", writes="SELECT, INSERT, UPDATE")
    op.execute("REVOKE DELETE ON automation.executions FROM itsm_app")
    _force_rls("automation.execution_idempotency_keys", writes="SELECT, INSERT")
    op.execute(
        "REVOKE UPDATE, DELETE ON automation.execution_idempotency_keys FROM itsm_app"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS automation.execution_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS automation.executions")
    op.execute("DROP TABLE IF EXISTS automation.execution_counters")
