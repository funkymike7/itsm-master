"""Incident investigations and queued_investigation flag. FORCE RLS.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-03

Does not change the incident state machine. Review/drafts wait for KNW-002.
"""

from __future__ import annotations

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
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
        ALTER TABLE incident.incidents
            ADD COLUMN queued_investigation BOOLEAN NOT NULL DEFAULT false
        """
    )
    op.execute(
        """
        CREATE TABLE ai.investigation_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE ai.investigations (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            incident_id UUID NOT NULL,
            state TEXT NOT NULL,
            extracted_context JSONB NOT NULL DEFAULT '{}'::jsonb,
            observations JSONB NOT NULL DEFAULT '[]'::jsonb,
            hypotheses JSONB NOT NULL DEFAULT '[]'::jsonb,
            missing_evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
            citation_revision_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            confidence_limitations TEXT,
            next_steps JSONB NOT NULL DEFAULT '[]'::jsonb,
            invocation_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            tools_used JSONB NOT NULL DEFAULT '[]'::jsonb,
            error_code TEXT,
            error_detail TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT ai_invst_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT ai_invst_display UNIQUE (tenant_id, display_id),
            CONSTRAINT ai_invst_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id),
            CONSTRAINT ai_invst_state_chk CHECK (state IN (
                'queued', 'running', 'completed', 'failed'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ai_invst_incident_idx
        ON ai.investigations (tenant_id, incident_id, id)
        """
    )
    op.execute(
        """
        CREATE TABLE ai.investigation_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            investigation_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT ai_invst_idem_fk
                FOREIGN KEY (tenant_id, investigation_id)
                REFERENCES ai.investigations (tenant_id, id)
        )
        """
    )
    _force_rls("ai.investigation_counters")
    _force_rls("ai.investigations")
    _force_rls("ai.investigation_idempotency_keys", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON ai.investigation_idempotency_keys FROM itsm_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ai.investigation_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS ai.investigations")
    op.execute("DROP TABLE IF EXISTS ai.investigation_counters")
    op.execute("ALTER TABLE incident.incidents DROP COLUMN IF EXISTS queued_investigation")
