"""AI provider catalog, immutable prompts, invocation log. FORCE RLS.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-03

GRANT USAGE on schema ai only. knowledge/automation/approval stay revoked.
Live provider kinds exist as disabled catalog rows; the mock is the default.
"""

from __future__ import annotations

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "ai.display_counters",
    "ai.providers",
    "ai.prompt_revisions",
    "ai.invocations",
    "ai.idempotency_keys",
)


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
    op.execute("GRANT USAGE ON SCHEMA ai TO itsm_app")
    op.execute(
        """
        CREATE TABLE ai.display_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE ai.providers (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,
            residency TEXT NOT NULL,
            enabled BOOLEAN NOT NULL DEFAULT false,
            max_tokens INT NOT NULL DEFAULT 4096,
            max_cost_micros BIGINT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT ai_providers_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT ai_providers_display UNIQUE (tenant_id, display_id),
            CONSTRAINT ai_providers_name UNIQUE (tenant_id, name),
            CONSTRAINT ai_providers_kind_chk CHECK (kind IN (
                'mock', 'openai', 'anthropic', 'gemini', 'ollama_compat'
            )),
            CONSTRAINT ai_providers_max_tokens_chk CHECK (max_tokens >= 1)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE ai.prompt_revisions (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            agent_role TEXT NOT NULL,
            version INT NOT NULL,
            prompt_text TEXT NOT NULL,
            input_schema JSONB NOT NULL,
            output_schema JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT ai_prompts_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT ai_prompts_display UNIQUE (tenant_id, display_id),
            CONSTRAINT ai_prompts_agent_version UNIQUE (tenant_id, agent_role, version),
            CONSTRAINT ai_prompts_agent_chk CHECK (agent_role IN (
                'triage', 'retrieval', 'investigation', 'documentation'
            )),
            CONSTRAINT ai_prompts_version_chk CHECK (version >= 1)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE ai.invocations (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            provider_kind TEXT NOT NULL,
            prompt_revision_id UUID NOT NULL,
            agent TEXT NOT NULL,
            agent_version TEXT NOT NULL,
            evidence_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            token_prompt INT NOT NULL,
            token_completion INT NOT NULL,
            cost_micros BIGINT NOT NULL DEFAULT 0,
            schema_valid BOOLEAN NOT NULL,
            status TEXT NOT NULL,
            input_digest TEXT NOT NULL,
            output JSONB,
            error_detail TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT ai_inv_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT ai_inv_display UNIQUE (tenant_id, display_id),
            CONSTRAINT ai_inv_prompt_fk
                FOREIGN KEY (tenant_id, prompt_revision_id)
                REFERENCES ai.prompt_revisions (tenant_id, id),
            CONSTRAINT ai_inv_agent_chk CHECK (agent IN (
                'triage', 'retrieval', 'investigation', 'documentation'
            )),
            CONSTRAINT ai_inv_status_chk CHECK (status IN (
                'ok', 'schema_invalid', 'provider_outage', 'budget_exhausted'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ai_inv_tenant_created_idx
        ON ai.invocations (tenant_id, created_at)
        """
    )
    op.execute(
        """
        CREATE TABLE ai.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            invocation_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT ai_idem_inv_fk
                FOREIGN KEY (tenant_id, invocation_id)
                REFERENCES ai.invocations (tenant_id, id)
        )
        """
    )
    _force_rls("ai.display_counters")
    _force_rls("ai.providers")
    _force_rls("ai.prompt_revisions", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON ai.prompt_revisions FROM itsm_app")
    _force_rls("ai.invocations", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON ai.invocations FROM itsm_app")
    _force_rls("ai.idempotency_keys", writes="SELECT, INSERT")
    op.execute("REVOKE UPDATE, DELETE ON ai.idempotency_keys FROM itsm_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ai.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS ai.invocations")
    op.execute("DROP TABLE IF EXISTS ai.prompt_revisions")
    op.execute("DROP TABLE IF EXISTS ai.providers")
    op.execute("DROP TABLE IF EXISTS ai.display_counters")
    op.execute("REVOKE USAGE ON SCHEMA ai FROM itsm_app")
