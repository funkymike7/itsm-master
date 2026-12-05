"""Event-to-event graph edges and multi-group membership. FORCE RLS.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "events.relationship_counters",
    "events.relationships",
    "events.relationship_revisions",
    "events.graph_group_counters",
    "events.graph_groups",
    "events.graph_group_members",
)

EDGE_TYPES = (
    "PARENT_OF",
    "CAUSES",
    "POTENTIALLY_CAUSES",
    "SYMPTOM_OF",
    "ROOT_CAUSE_OF",
    "CORRELATED_WITH",
    "DUPLICATE_OF",
    "DEPENDS_ON",
    "PRECEDES",
    "RECURRENCE_OF",
    "ESCALATION_OF",
    "RECOVERY_OF",
    "CONTRIBUTES_TO",
    "RELATED_CHANGE",
    "SAME_RESOURCE",
    "SAME_SERVICE",
    "SAME_TRANSACTION",
    "SAME_FAILURE_DOMAIN",
    "MANUALLY_RELATED",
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
    types_sql = ", ".join(f"'{item}'" for item in EDGE_TYPES)
    op.execute(
        """
        CREATE TABLE events.relationship_counters (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            last_value INT NOT NULL,
            PRIMARY KEY (tenant_id)
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE events.relationships (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            source_event_id UUID NOT NULL,
            target_event_id UUID NOT NULL,
            relationship_type TEXT NOT NULL,
            direction TEXT NOT NULL,
            status TEXT NOT NULL,
            confidence NUMERIC(5,2),
            evidence_coverage NUMERIC(5,2),
            reason TEXT,
            evidence JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            correlation_group_id UUID,
            creation_method TEXT NOT NULL,
            revision INT NOT NULL DEFAULT 1,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT events_rel_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT events_rel_display UNIQUE (tenant_id, display_id),
            CONSTRAINT events_rel_source_fk
                FOREIGN KEY (tenant_id, source_event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT events_rel_target_fk
                FOREIGN KEY (tenant_id, target_event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT events_rel_self_chk
                CHECK (source_event_id <> target_event_id),
            CONSTRAINT events_rel_symmetric_order_chk
                CHECK (direction <> 'SYMMETRIC' OR source_event_id < target_event_id),
            CONSTRAINT events_rel_type_chk
                CHECK (relationship_type IN ({types_sql})),
            CONSTRAINT events_rel_direction_chk
                CHECK (direction IN ('DIRECTED', 'SYMMETRIC')),
            CONSTRAINT events_rel_status_chk
                CHECK (status IN (
                    'PROPOSED', 'ACTIVE', 'VALIDATED', 'REJECTED',
                    'EXPIRED', 'INVALIDATED', 'ARCHIVED'
                )),
            CONSTRAINT events_rel_confidence_chk
                CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 100)),
            CONSTRAINT events_rel_coverage_chk
                CHECK (
                    evidence_coverage IS NULL
                    OR (evidence_coverage >= 0 AND evidence_coverage <= 100)
                ),
            CONSTRAINT events_rel_method_chk
                CHECK (creation_method IN ('MANUAL', 'SYSTEM', 'SEED'))
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX events_rel_live_uidx
        ON events.relationships (
            tenant_id, source_event_id, target_event_id, relationship_type
        )
        WHERE status IN ('PROPOSED', 'ACTIVE', 'VALIDATED')
        """
    )
    op.execute(
        """
        CREATE INDEX events_rel_reverse_idx
        ON events.relationships (tenant_id, target_event_id, relationship_type, status)
        """
    )
    op.execute(
        """
        CREATE INDEX events_rel_source_idx
        ON events.relationships (tenant_id, source_event_id, relationship_type, status)
        """
    )
    op.execute(
        """
        CREATE TABLE events.relationship_revisions (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            relationship_id UUID NOT NULL,
            revision INT NOT NULL,
            snapshot JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (tenant_id, relationship_id, revision),
            CONSTRAINT events_relrev_fk
                FOREIGN KEY (tenant_id, relationship_id)
                REFERENCES events.relationships (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE events.graph_group_counters (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            last_value INT NOT NULL,
            PRIMARY KEY (tenant_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE events.graph_groups (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            status TEXT NOT NULL,
            label TEXT,
            candidate_roots JSONB NOT NULL DEFAULT '[]'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT events_gg_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT events_gg_display UNIQUE (tenant_id, display_id),
            CONSTRAINT events_gg_status_chk CHECK (status IN ('open', 'cleared'))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE events.graph_group_members (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            group_id UUID NOT NULL,
            event_id UUID NOT NULL,
            added_at TIMESTAMPTZ NOT NULL,
            added_by UUID NOT NULL,
            PRIMARY KEY (tenant_id, group_id, event_id),
            CONSTRAINT events_ggm_group_fk
                FOREIGN KEY (tenant_id, group_id)
                REFERENCES events.graph_groups (tenant_id, id),
            CONSTRAINT events_ggm_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX events_ggm_event_idx
        ON events.graph_group_members (tenant_id, event_id)
        """
    )
    _force_rls("events.relationship_counters", writes="SELECT, INSERT, UPDATE")
    _force_rls("events.relationships", writes="SELECT, INSERT, UPDATE")
    _force_rls("events.relationship_revisions", writes="SELECT, INSERT")
    _force_rls("events.graph_group_counters", writes="SELECT, INSERT, UPDATE")
    _force_rls("events.graph_groups", writes="SELECT, INSERT, UPDATE")
    _force_rls("events.graph_group_members", writes="SELECT, INSERT, DELETE")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
