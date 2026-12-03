"""Problem records, activities, incident links, FORCE RLS.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "problem.display_counters",
    "problem.problems",
    "problem.activities",
    "problem.idempotency_keys",
    "problem.incident_links",
)


def _force_rls(table: str) -> None:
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
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO itsm_app")
    op.execute(f"REVOKE TRUNCATE ON {table} FROM itsm_app")


def upgrade() -> None:
    op.execute("GRANT USAGE ON SCHEMA problem TO itsm_app")
    op.execute(
        """
        CREATE TABLE problem.display_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE problem.problems (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            source TEXT NOT NULL,
            summary TEXT NOT NULL,
            description TEXT,
            state TEXT NOT NULL,
            service_id TEXT,
            configuration_item_id TEXT,
            evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
            hypotheses JSONB NOT NULL DEFAULT '[]'::jsonb,
            confirmed_cause TEXT,
            workaround TEXT,
            recurrence_count INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT problems_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT problems_tenant_display UNIQUE (tenant_id, display_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX problems_tenant_state_idx ON problem.problems (tenant_id, state, id)"
    )
    op.execute(
        """
        CREATE TABLE problem.activities (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            problem_id UUID NOT NULL,
            kind TEXT NOT NULL,
            visibility TEXT NOT NULL,
            body TEXT,
            actor TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            CONSTRAINT activities_problem_fk
                FOREIGN KEY (tenant_id, problem_id)
                REFERENCES problem.problems (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX activities_problem_idx
        ON problem.activities (tenant_id, problem_id, created_at, id)
        """
    )
    op.execute(
        """
        CREATE TABLE problem.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            problem_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT idempotency_problem_fk
                FOREIGN KEY (tenant_id, problem_id)
                REFERENCES problem.problems (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE problem.incident_links (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            problem_id UUID NOT NULL,
            incident_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (tenant_id, problem_id, incident_id),
            CONSTRAINT incident_links_problem_fk
                FOREIGN KEY (tenant_id, problem_id)
                REFERENCES problem.problems (tenant_id, id),
            CONSTRAINT incident_links_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX incident_links_incident_idx
        ON problem.incident_links (tenant_id, incident_id)
        """
    )
    for table in TABLES:
        _force_rls(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS problem.incident_links")
    op.execute("DROP TABLE IF EXISTS problem.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS problem.activities")
    op.execute("DROP TABLE IF EXISTS problem.problems")
    op.execute("DROP TABLE IF EXISTS problem.display_counters")
    op.execute("REVOKE USAGE ON SCHEMA problem FROM itsm_app")
