"""Append-only OI identification assessments. FORCE RLS. Never Execute.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "intelligence.assessment_counters",
    "intelligence.assessments",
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
    op.execute(
        """
        CREATE TABLE intelligence.assessment_counters (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            last_value INT NOT NULL,
            PRIMARY KEY (tenant_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.assessments (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            event_id UUID NOT NULL,
            display_id TEXT NOT NULL,
            decision TEXT NOT NULL,
            matched_definition_id UUID,
            matched_revision_id UUID,
            identification_score NUMERIC(6,2),
            evidence_coverage NUMERIC(6,2),
            confidence_margin NUMERIC(6,2),
            factor_scores JSONB NOT NULL DEFAULT '{}'::jsonb,
            scorecards JSONB NOT NULL DEFAULT '{}'::jsonb,
            candidates JSONB NOT NULL DEFAULT '[]'::jsonb,
            missing_evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
            contradictions JSONB NOT NULL DEFAULT '[]'::jsonb,
            scoring_profile_id TEXT NOT NULL,
            scoring_profile_version INT NOT NULL,
            llm_status TEXT NOT NULL,
            llm_score NUMERIC(6,2),
            ai_model_id TEXT,
            ai_prompt_version TEXT,
            auto_remediation TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_assess_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_assess_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_assess_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT intelligence_assess_def_fk
                FOREIGN KEY (tenant_id, matched_definition_id)
                REFERENCES intelligence.definitions (tenant_id, id),
            CONSTRAINT intelligence_assess_rev_fk
                FOREIGN KEY (tenant_id, matched_revision_id)
                REFERENCES intelligence.definition_revisions (tenant_id, id),
            CONSTRAINT intelligence_assess_decision_chk CHECK (decision IN (
                'IDENTIFIED', 'AMBIGUOUS', 'UNKNOWN', 'PENDING', 'FAILED'
            )),
            CONSTRAINT intelligence_assess_llm_chk CHECK (llm_status IN (
                'abstained', 'scored', 'outage', 'invalid'
            )),
            CONSTRAINT intelligence_assess_auto_chk CHECK (
                auto_remediation IS NULL
                OR auto_remediation IN ('NO', 'REVIEW', 'CONDITIONAL')
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_assess_event_idx
        ON intelligence.assessments (tenant_id, event_id, created_at DESC)
        """
    )
    _force_rls("intelligence.assessment_counters", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.assessments", writes="SELECT, INSERT")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
