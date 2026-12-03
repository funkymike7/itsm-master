"""Knowledge articles, immutable revisions, embeddings, error codes. FORCE RLS.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-03

GRANT USAGE on schema knowledge only. automation/approval/reporting stay revoked.
Lab embeddings are vector(768). Review transitions wait for ITSM-KNW-002.
"""

from __future__ import annotations

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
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
    op.execute("GRANT USAGE ON SCHEMA knowledge TO itsm_app")
    op.execute(
        """
        CREATE TABLE knowledge.display_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.articles (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            lifecycle TEXT NOT NULL,
            visibility TEXT NOT NULL,
            current_revision_id UUID,
            expiry TIMESTAMPTZ,
            last_verified_at TIMESTAMPTZ,
            known_error_problem_id TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT knowledge_articles_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT knowledge_articles_display UNIQUE (tenant_id, display_id),
            CONSTRAINT knowledge_articles_lifecycle_chk CHECK (lifecycle IN (
                'draft', 'technical_review', 'testing', 'approved',
                'published', 'revalidation_required', 'retired'
            )),
            CONSTRAINT knowledge_articles_visibility_chk CHECK (visibility IN (
                'internal', 'public'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.revisions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            article_id UUID NOT NULL,
            revision INT NOT NULL,
            title TEXT NOT NULL,
            symptoms TEXT NOT NULL DEFAULT '',
            keywords TEXT NOT NULL DEFAULT '',
            platform TEXT,
            version TEXT,
            impact TEXT NOT NULL DEFAULT '',
            hypotheses JSONB NOT NULL DEFAULT '[]'::jsonb,
            confirmed_cause TEXT,
            prerequisites TEXT NOT NULL DEFAULT '',
            diagnostic_procedure TEXT NOT NULL DEFAULT '',
            proposed_resolution TEXT NOT NULL DEFAULT '',
            artifact_revision TEXT,
            risks TEXT NOT NULL DEFAULT '',
            rollback_applicability TEXT NOT NULL DEFAULT '',
            validation_criteria TEXT NOT NULL DEFAULT '',
            evidence_references JSONB NOT NULL DEFAULT '[]'::jsonb,
            author_model_provenance TEXT,
            reviewer TEXT,
            review_date TIMESTAMPTZ,
            expiry TIMESTAMPTZ,
            visibility TEXT NOT NULL,
            search_tsv tsvector GENERATED ALWAYS AS (
                setweight(to_tsvector('english', coalesce(title, '')), 'A')
                || setweight(to_tsvector('english', coalesce(symptoms, '')), 'B')
                || setweight(to_tsvector('english', coalesce(keywords, '')), 'A')
                || setweight(to_tsvector('english', coalesce(diagnostic_procedure, '')), 'C')
            ) STORED,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT knowledge_rev_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT knowledge_rev_number UNIQUE (tenant_id, article_id, revision),
            CONSTRAINT knowledge_rev_article_fk
                FOREIGN KEY (tenant_id, article_id)
                REFERENCES knowledge.articles (tenant_id, id),
            CONSTRAINT knowledge_rev_number_chk CHECK (revision >= 1),
            CONSTRAINT knowledge_rev_visibility_chk CHECK (visibility IN (
                'internal', 'public'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX knowledge_rev_tsv_idx
        ON knowledge.revisions USING GIN (search_tsv)
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.embeddings (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            revision_id UUID NOT NULL,
            model_id TEXT NOT NULL,
            dim INT NOT NULL,
            embedding vector(768) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT knowledge_emb_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT knowledge_emb_revision UNIQUE (tenant_id, revision_id),
            CONSTRAINT knowledge_emb_rev_fk
                FOREIGN KEY (tenant_id, revision_id)
                REFERENCES knowledge.revisions (tenant_id, id),
            CONSTRAINT knowledge_emb_dim_chk CHECK (dim = 768)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.error_codes (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            revision_id UUID NOT NULL,
            code TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (tenant_id, revision_id, code),
            CONSTRAINT knowledge_err_rev_fk
                FOREIGN KEY (tenant_id, revision_id)
                REFERENCES knowledge.revisions (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX knowledge_err_code_idx
        ON knowledge.error_codes (tenant_id, code)
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            article_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT knowledge_idem_article_fk
                FOREIGN KEY (tenant_id, article_id)
                REFERENCES knowledge.articles (tenant_id, id)
        )
        """
    )
    _force_rls("knowledge.display_counters")
    _force_rls("knowledge.articles")
    _force_rls("knowledge.revisions", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON knowledge.revisions FROM itsm_app")
    _force_rls("knowledge.embeddings", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON knowledge.embeddings FROM itsm_app")
    _force_rls("knowledge.error_codes", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON knowledge.error_codes FROM itsm_app")
    _force_rls("knowledge.idempotency_keys", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON knowledge.idempotency_keys FROM itsm_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS knowledge.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS knowledge.error_codes")
    op.execute("DROP TABLE IF EXISTS knowledge.embeddings")
    op.execute("DROP TABLE IF EXISTS knowledge.revisions")
    op.execute("DROP TABLE IF EXISTS knowledge.articles")
    op.execute("DROP TABLE IF EXISTS knowledge.display_counters")
    op.execute("REVOKE USAGE ON SCHEMA knowledge FROM itsm_app")
