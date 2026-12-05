"""Stored RCA, impact, topology snapshots, and event-to-ITSM links.

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "intelligence.rca_counters",
    "intelligence.impact_counters",
    "intelligence.topology_snapshot_counters",
    "intelligence.topology_snapshots",
    "intelligence.root_cause_assessments",
    "intelligence.impact_assessments",
    "events.record_link_counters",
    "events.record_links",
)

RELATED_TYPES = (
    "INCIDENT",
    "MAJOR_INCIDENT",
    "PROBLEM",
    "KNOWN_ERROR",
    "CHANGE",
    "RELEASE",
    "CI",
    "SERVICE",
    "SERVICE_REQUEST",
    "WORK_ORDER",
    "KNOWLEDGE",
    "REMEDIATION_DEFINITION",
    "REMEDIATION_EXECUTION",
    "MAINTENANCE_WINDOW",
    "SLA",
    "EXTERNAL_RECORD",
)

LINK_REL_TYPES = (
    "ASSOCIATED",
    "SUSPECTED",
    "CONFIRMED",
    "RELATED_CHANGE",
    "EVIDENCE_FOR",
    "CAUSED_BY",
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
    related_sql = ", ".join(f"'{item}'" for item in RELATED_TYPES)
    link_rel_sql = ", ".join(f"'{item}'" for item in LINK_REL_TYPES)
    op.execute(
        """
        CREATE TABLE intelligence.rca_counters (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            last_value INT NOT NULL,
            PRIMARY KEY (tenant_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.impact_counters (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            last_value INT NOT NULL,
            PRIMARY KEY (tenant_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.topology_snapshot_counters (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            last_value INT NOT NULL,
            PRIMARY KEY (tenant_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.topology_snapshots (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            event_id UUID,
            root_ci_id UUID,
            digest TEXT NOT NULL,
            snapshot JSONB NOT NULL,
            captured_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_topsnap_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_topsnap_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_topsnap_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_topsnap_event_idx
        ON intelligence.topology_snapshots (tenant_id, event_id, captured_at DESC)
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.root_cause_assessments (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            event_id UUID NOT NULL,
            display_id TEXT NOT NULL,
            status TEXT NOT NULL,
            confirmed BOOLEAN NOT NULL DEFAULT false,
            selected_event_id UUID,
            alternative_root_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            candidates JSONB NOT NULL DEFAULT '[]'::jsonb,
            factor_scores JSONB NOT NULL DEFAULT '{}'::jsonb,
            score NUMERIC(6,2),
            coverage NUMERIC(6,2),
            missing_diagnostics JSONB NOT NULL DEFAULT '[]'::jsonb,
            contradictions JSONB NOT NULL DEFAULT '[]'::jsonb,
            explanation TEXT,
            scoring_profile_id TEXT NOT NULL,
            scoring_profile_version INT NOT NULL,
            topology_snapshot_id UUID,
            creation_method TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_rca_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_rca_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_rca_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT intelligence_rca_selected_fk
                FOREIGN KEY (tenant_id, selected_event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT intelligence_rca_snap_fk
                FOREIGN KEY (tenant_id, topology_snapshot_id)
                REFERENCES intelligence.topology_snapshots (tenant_id, id),
            CONSTRAINT intelligence_rca_status_chk CHECK (status IN (
                'HYPOTHESIS', 'CANDIDATE', 'PROPOSED', 'VALIDATED', 'REJECTED'
            )),
            CONSTRAINT intelligence_rca_confirmed_chk CHECK (
                confirmed = false OR status = 'VALIDATED'
            ),
            CONSTRAINT intelligence_rca_method_chk CHECK (
                creation_method IN ('MANUAL', 'SYSTEM', 'SEED')
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_rca_event_idx
        ON intelligence.root_cause_assessments (tenant_id, event_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.impact_assessments (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            event_id UUID NOT NULL,
            display_id TEXT NOT NULL,
            outage BOOLEAN NOT NULL,
            redundancy_applied BOOLEAN NOT NULL DEFAULT false,
            observed_versus_inferred TEXT NOT NULL,
            affected_user_count INT,
            affected_customer_count INT,
            affected_service_count INT,
            availability_impact TEXT,
            performance_impact TEXT,
            sla_impact TEXT,
            business_impact_summary TEXT,
            impact_confidence NUMERIC(6,2),
            factor_scores JSONB NOT NULL DEFAULT '{}'::jsonb,
            score NUMERIC(6,2),
            coverage NUMERIC(6,2),
            health_status TEXT NOT NULL,
            criticality TEXT,
            failed_ci_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            healthy_redundant_peers JSONB NOT NULL DEFAULT '[]'::jsonb,
            affected_services JSONB NOT NULL DEFAULT '[]'::jsonb,
            scoring_profile_id TEXT NOT NULL,
            scoring_profile_version INT NOT NULL,
            topology_snapshot_id UUID,
            creation_method TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_imp_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_imp_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_imp_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT intelligence_imp_snap_fk
                FOREIGN KEY (tenant_id, topology_snapshot_id)
                REFERENCES intelligence.topology_snapshots (tenant_id, id),
            CONSTRAINT intelligence_imp_ovi_chk CHECK (
                observed_versus_inferred IN ('observed', 'inferred')
            ),
            CONSTRAINT intelligence_imp_health_chk CHECK (health_status IN (
                'ok', 'degraded', 'down', 'unknown'
            )),
            CONSTRAINT intelligence_imp_users_chk CHECK (
                affected_user_count IS NULL OR affected_user_count >= 0
            ),
            CONSTRAINT intelligence_imp_customers_chk CHECK (
                affected_customer_count IS NULL OR affected_customer_count >= 0
            ),
            CONSTRAINT intelligence_imp_method_chk CHECK (
                creation_method IN ('MANUAL', 'SYSTEM', 'SEED')
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_imp_event_idx
        ON intelligence.impact_assessments (tenant_id, event_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE TABLE events.record_link_counters (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            last_value INT NOT NULL,
            PRIMARY KEY (tenant_id)
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE events.record_links (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            event_id UUID NOT NULL,
            related_type TEXT NOT NULL,
            related_id UUID,
            related_display_id TEXT,
            related_system TEXT,
            relationship_type TEXT NOT NULL,
            status TEXT NOT NULL,
            confidence NUMERIC(5,2),
            evidence JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            creation_method TEXT NOT NULL,
            revision INT NOT NULL DEFAULT 1,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT events_rlink_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT events_rlink_display UNIQUE (tenant_id, display_id),
            CONSTRAINT events_rlink_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT events_rlink_type_chk CHECK (related_type IN ({related_sql})),
            CONSTRAINT events_rlink_rel_chk CHECK (relationship_type IN ({link_rel_sql})),
            CONSTRAINT events_rlink_status_chk CHECK (status IN (
                'ACTIVE', 'INACTIVE', 'ARCHIVED'
            )),
            CONSTRAINT events_rlink_confidence_chk CHECK (
                confidence IS NULL OR (confidence >= 0 AND confidence <= 100)
            ),
            CONSTRAINT events_rlink_method_chk CHECK (
                creation_method IN ('MANUAL', 'SYSTEM', 'SEED')
            ),
            CONSTRAINT events_rlink_target_chk CHECK (
                related_id IS NOT NULL OR related_display_id IS NOT NULL
            )
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX events_rlink_live_uidx
        ON events.record_links (
            tenant_id, event_id, related_type, related_id, relationship_type
        )
        WHERE status = 'ACTIVE' AND related_id IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE INDEX events_rlink_event_idx
        ON events.record_links (tenant_id, event_id, related_type, status)
        """
    )
    _force_rls("intelligence.rca_counters", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.impact_counters", writes="SELECT, INSERT, UPDATE")
    _force_rls(
        "intelligence.topology_snapshot_counters", writes="SELECT, INSERT, UPDATE"
    )
    _force_rls("intelligence.topology_snapshots", writes="SELECT, INSERT")
    _force_rls("intelligence.root_cause_assessments", writes="SELECT, INSERT")
    _force_rls("intelligence.impact_assessments", writes="SELECT, INSERT")
    _force_rls("events.record_link_counters", writes="SELECT, INSERT, UPDATE")
    _force_rls("events.record_links", writes="SELECT, INSERT, UPDATE")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
