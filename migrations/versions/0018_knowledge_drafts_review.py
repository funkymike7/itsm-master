"""Knowledge drafts, solutions, reviews, and incident links. FORCE RLS.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-03

Publication approval is not execution authorization. No remediation packages.
"""

from __future__ import annotations

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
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
    op.execute("ALTER TABLE knowledge.articles ADD COLUMN IF NOT EXISTS uncertainty TEXT")
    op.execute(
        """
        CREATE TABLE knowledge.solution_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.solutions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            investigation_id UUID,
            incident_id UUID,
            article_id UUID NOT NULL,
            recommended_article_id UUID,
            state TEXT NOT NULL,
            citations JSONB NOT NULL DEFAULT '[]'::jsonb,
            uncertainty TEXT NOT NULL,
            missing_evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
            diagnostic_procedure TEXT NOT NULL DEFAULT '',
            proposed_resolution TEXT NOT NULL DEFAULT '',
            error_code TEXT,
            error_detail TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT knowledge_sol_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT knowledge_sol_display UNIQUE (tenant_id, display_id),
            CONSTRAINT knowledge_sol_article_fk
                FOREIGN KEY (tenant_id, article_id)
                REFERENCES knowledge.articles (tenant_id, id),
            CONSTRAINT knowledge_sol_inv_fk
                FOREIGN KEY (tenant_id, investigation_id)
                REFERENCES ai.investigations (tenant_id, id),
            CONSTRAINT knowledge_sol_inc_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id),
            CONSTRAINT knowledge_sol_state_chk CHECK (state IN (
                'generated', 'recommended', 'review_requested',
                'changes_requested', 'approved', 'rejected', 'failed'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX knowledge_sol_investigation_uidx
        ON knowledge.solutions (tenant_id, investigation_id)
        WHERE investigation_id IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.solution_reviews (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            solution_id UUID NOT NULL,
            action TEXT NOT NULL,
            reason TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT knowledge_revw_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT knowledge_revw_sol_fk
                FOREIGN KEY (tenant_id, solution_id)
                REFERENCES knowledge.solutions (tenant_id, id),
            CONSTRAINT knowledge_revw_action_chk CHECK (action IN (
                'request_changes', 'approve_documentation', 'reject'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.solution_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            solution_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT knowledge_sol_idem_fk
                FOREIGN KEY (tenant_id, solution_id)
                REFERENCES knowledge.solutions (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.incident_links (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            incident_id UUID NOT NULL,
            article_id UUID NOT NULL,
            solution_id UUID,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (tenant_id, incident_id, article_id),
            CONSTRAINT knowledge_inc_link_inc_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id),
            CONSTRAINT knowledge_inc_link_art_fk
                FOREIGN KEY (tenant_id, article_id)
                REFERENCES knowledge.articles (tenant_id, id),
            CONSTRAINT knowledge_inc_link_sol_fk
                FOREIGN KEY (tenant_id, solution_id)
                REFERENCES knowledge.solutions (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.outcomes (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            article_id UUID NOT NULL,
            recommended_count INT NOT NULL DEFAULT 0,
            selected_count INT NOT NULL DEFAULT 0,
            success_count INT NOT NULL DEFAULT 0,
            failure_count INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            PRIMARY KEY (tenant_id, article_id),
            CONSTRAINT knowledge_out_article_fk
                FOREIGN KEY (tenant_id, article_id)
                REFERENCES knowledge.articles (tenant_id, id)
        )
        """
    )
    _force_rls("knowledge.solution_counters")
    _force_rls("knowledge.solutions")
    _force_rls("knowledge.solution_reviews", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON knowledge.solution_reviews FROM itsm_app")
    _force_rls("knowledge.solution_idempotency_keys", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON knowledge.solution_idempotency_keys FROM itsm_app")
    _force_rls("knowledge.incident_links")
    _force_rls("knowledge.outcomes")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS knowledge.outcomes")
    op.execute("DROP TABLE IF EXISTS knowledge.incident_links")
    op.execute("DROP TABLE IF EXISTS knowledge.solution_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS knowledge.solution_reviews")
    op.execute("DROP TABLE IF EXISTS knowledge.solutions")
    op.execute("DROP TABLE IF EXISTS knowledge.solution_counters")
    op.execute("ALTER TABLE knowledge.articles DROP COLUMN IF EXISTS uncertainty")
