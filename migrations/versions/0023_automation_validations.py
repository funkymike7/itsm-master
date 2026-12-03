"""Independent G9 validations. FORCE RLS. Incident recovery-review flag.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-03

Validations are INSERT/SELECT. Execution state may become validation_failed.
Incident flag does not change incident.state.
"""

from __future__ import annotations

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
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
        ALTER TABLE automation.executions
        ADD COLUMN IF NOT EXISTS executor_subject TEXT NOT NULL DEFAULT ''
        """
    )
    op.execute(
        """
        ALTER TABLE automation.executions
        DROP CONSTRAINT IF EXISTS automation_exec_state_chk
        """
    )
    op.execute(
        """
        ALTER TABLE automation.executions
        ADD CONSTRAINT automation_exec_state_chk CHECK (state IN (
            'queued', 'started', 'completed', 'failed', 'denied',
            'cancelled', 'validation_failed'
        ))
        """
    )
    op.execute(
        """
        ALTER TABLE incident.incidents
        ADD COLUMN IF NOT EXISTS recovery_review_required BOOLEAN NOT NULL DEFAULT false
        """
    )
    op.execute(
        """
        CREATE TABLE automation.validation_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE automation.validations (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            execution_id UUID NOT NULL,
            validator_subject TEXT NOT NULL,
            recovered BOOLEAN NOT NULL,
            observations JSONB NOT NULL DEFAULT '{}'::jsonb,
            recovery_review_required BOOLEAN NOT NULL DEFAULT false,
            rollback_attempted BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT automation_val_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT automation_val_display UNIQUE (tenant_id, display_id),
            CONSTRAINT automation_val_execution_fk
                FOREIGN KEY (tenant_id, execution_id)
                REFERENCES automation.executions (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX automation_val_execution_idx
        ON automation.validations (tenant_id, execution_id, id)
        """
    )
    op.execute(
        """
        CREATE TABLE automation.validation_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            validation_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT automation_val_idem_fk
                FOREIGN KEY (tenant_id, validation_id)
                REFERENCES automation.validations (tenant_id, id)
        )
        """
    )
    _force_rls("automation.validation_counters")
    _force_rls("automation.validations", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON automation.validations FROM itsm_app")
    _force_rls("automation.validation_idempotency_keys", writes="SELECT, INSERT")
    op.execute(
        "REVOKE UPDATE, DELETE ON automation.validation_idempotency_keys FROM itsm_app"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS automation.validation_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS automation.validations")
    op.execute("DROP TABLE IF EXISTS automation.validation_counters")
    op.execute(
        "ALTER TABLE incident.incidents DROP COLUMN IF EXISTS recovery_review_required"
    )
    op.execute(
        "ALTER TABLE automation.executions DROP COLUMN IF EXISTS executor_subject"
    )
