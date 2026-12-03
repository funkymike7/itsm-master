"""Improvement register in reporting. FORCE RLS. Phase 7 exit.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "reporting.improvement_counters",
    "reporting.improvements",
    "reporting.improvement_idempotency_keys",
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
    op.execute(
        """
        CREATE TABLE reporting.improvement_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE reporting.improvements (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            summary TEXT NOT NULL,
            state TEXT NOT NULL,
            owner TEXT,
            incident_id UUID,
            pir_id UUID,
            problem_id UUID,
            change_id UUID,
            release_id UUID,
            expected_benefit_value NUMERIC,
            expected_benefit_unit TEXT,
            measured_benefit_value NUMERIC,
            measured_benefit_unit TEXT,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT improvements_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT improvements_tenant_display UNIQUE (tenant_id, display_id),
            CONSTRAINT improvements_state_chk CHECK (state IN (
                'identified', 'assessing', 'in_progress', 'verified', 'closed', 'cancelled'
            )),
            CONSTRAINT improvements_incident_fk
                FOREIGN KEY (tenant_id, incident_id)
                REFERENCES incident.incidents (tenant_id, id),
            CONSTRAINT improvements_pir_fk
                FOREIGN KEY (tenant_id, pir_id)
                REFERENCES incident.post_incident_reviews (tenant_id, id),
            CONSTRAINT improvements_problem_fk
                FOREIGN KEY (tenant_id, problem_id)
                REFERENCES problem.problems (tenant_id, id),
            CONSTRAINT improvements_change_fk
                FOREIGN KEY (tenant_id, change_id)
                REFERENCES change.changes (tenant_id, id),
            CONSTRAINT improvements_release_fk
                FOREIGN KEY (tenant_id, release_id)
                REFERENCES change.releases (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX improvements_tenant_state_idx
        ON reporting.improvements (tenant_id, state, id)
        """
    )
    op.execute(
        """
        CREATE TABLE reporting.improvement_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            resource_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key)
        )
        """
    )
    for table in TABLES:
        _force_rls(table)
    op.execute(
        """
        CREATE FUNCTION reporting.linked_record_visibility(kind text, rec_id uuid)
        RETURNS text
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog
        AS $$
        DECLARE
            found_tenant uuid;
        BEGIN
            IF rec_id IS NULL THEN
                RETURN 'missing';
            END IF;
            IF kind = 'incident' THEN
                SELECT tenant_id INTO found_tenant FROM incident.incidents WHERE id = rec_id;
            ELSIF kind = 'pir' THEN
                SELECT tenant_id INTO found_tenant
                FROM incident.post_incident_reviews WHERE id = rec_id;
            ELSIF kind = 'problem' THEN
                SELECT tenant_id INTO found_tenant FROM problem.problems WHERE id = rec_id;
            ELSIF kind = 'change' THEN
                SELECT tenant_id INTO found_tenant FROM change.changes WHERE id = rec_id;
            ELSIF kind = 'release' THEN
                SELECT tenant_id INTO found_tenant FROM change.releases WHERE id = rec_id;
            ELSE
                RETURN 'missing';
            END IF;
            IF found_tenant IS NULL THEN
                RETURN 'missing';
            END IF;
            IF found_tenant = NULLIF(current_setting('app.tenant_id', true), '')::uuid THEN
                RETURN 'this_tenant';
            END IF;
            RETURN 'other_tenant';
        END;
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION reporting.linked_record_visibility(text, uuid) FROM PUBLIC")
    op.execute(
        "GRANT EXECUTE ON FUNCTION reporting.linked_record_visibility(text, uuid) TO itsm_app"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS reporting.linked_record_visibility(text, uuid)")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
