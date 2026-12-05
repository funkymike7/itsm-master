"""Scheduled agents, proposals, feedback, replay, and calibration.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "intelligence.display_counters",
    "intelligence.knowledge_sources",
    "intelligence.agent_schedules",
    "intelligence.agent_runs",
    "intelligence.knowledge_proposals",
    "intelligence.feedback_labels",
    "intelligence.replay_runs",
    "intelligence.calibration_reports",
)

JOB_TYPES = (
    "unknown_event_analysis",
    "unknown_event_clustering",
    "missed_relationship_discovery",
    "rca_reevaluation",
    "historical_relationship_patterns",
    "cmdb_dependency_reevaluation",
    "vendor_documentation",
    "relationship_definition_discovery",
    "false_match_analysis",
    "remediation_outcome_analysis",
    "definition_expansion_calibration",
    "incident_resolution_learning",
)

RUN_STATUSES = (
    "PENDING",
    "LEASED",
    "RUNNING",
    "SUCCEEDED",
    "FAILED",
    "CANCELLED",
    "DEAD_LETTER",
    "BUDGET_EXHAUSTED",
)

PROPOSAL_STATUSES = ("DRAFT", "IN_REVIEW", "APPROVED", "REJECTED", "PUBLISHED")
REGRESSION_STATUSES = ("PENDING", "PASSED", "FAILED", "SKIPPED")
FETCH_STATUSES = ("never", "ok", "stale", "blocked", "error")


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
    jobs_sql = ", ".join(f"'{item}'" for item in JOB_TYPES)
    run_sql = ", ".join(f"'{item}'" for item in RUN_STATUSES)
    proposal_sql = ", ".join(f"'{item}'" for item in PROPOSAL_STATUSES)
    regression_sql = ", ".join(f"'{item}'" for item in REGRESSION_STATUSES)
    fetch_sql = ", ".join(f"'{item}'" for item in FETCH_STATUSES)
    op.execute(
        """
        CREATE TABLE intelligence.display_counters (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            kind TEXT NOT NULL,
            last_value INT NOT NULL,
            PRIMARY KEY (tenant_id, kind)
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE intelligence.knowledge_sources (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            url TEXT NOT NULL,
            domain TEXT NOT NULL,
            vendor TEXT,
            product TEXT,
            version TEXT,
            authority_tier TEXT NOT NULL DEFAULT 'unverified',
            license_terms TEXT,
            crawl_permission BOOLEAN NOT NULL DEFAULT false,
            refresh_cadence TEXT,
            last_checked TIMESTAMPTZ,
            last_changed TIMESTAMPTZ,
            content_hash TEXT,
            fetch_status TEXT NOT NULL DEFAULT 'never',
            evidence JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            allowlisted BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_ksrc_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_ksrc_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_ksrc_url UNIQUE (tenant_id, url),
            CONSTRAINT intelligence_ksrc_fetch_chk CHECK (fetch_status IN ({fetch_sql})),
            CONSTRAINT intelligence_ksrc_https_chk CHECK (lower(url) LIKE 'https://%')
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_ksrc_domain_idx
        ON intelligence.knowledge_sources (tenant_id, domain, fetch_status)
        """
    )
    op.execute(
        f"""
        CREATE TABLE intelligence.agent_schedules (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            job_type TEXT NOT NULL,
            cron_utc TEXT NOT NULL,
            enabled BOOLEAN NOT NULL DEFAULT true,
            next_run_at TIMESTAMPTZ,
            last_run_at TIMESTAMPTZ,
            timeout_seconds INT NOT NULL DEFAULT 60,
            max_attempts INT NOT NULL DEFAULT 3,
            lease_seconds INT NOT NULL DEFAULT 30,
            budget_units INT NOT NULL DEFAULT 20,
            budget_used INT NOT NULL DEFAULT 0,
            coalesce_key TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_asched_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_asched_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_asched_job_chk CHECK (job_type IN ({jobs_sql})),
            CONSTRAINT intelligence_asched_timeout_chk CHECK (timeout_seconds > 0),
            CONSTRAINT intelligence_asched_attempts_chk CHECK (max_attempts >= 1),
            CONSTRAINT intelligence_asched_lease_chk CHECK (lease_seconds > 0),
            CONSTRAINT intelligence_asched_budget_chk CHECK (
                budget_units >= 0 AND budget_used >= 0
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_asched_due_idx
        ON intelligence.agent_schedules (tenant_id, enabled, next_run_at)
        """
    )
    op.execute(
        f"""
        CREATE TABLE intelligence.agent_runs (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            schedule_id UUID NOT NULL,
            status TEXT NOT NULL,
            attempt INT NOT NULL DEFAULT 0,
            lease_owner TEXT,
            lease_expires_at TIMESTAMPTZ,
            heartbeat_at TIMESTAMPTZ,
            started_at TIMESTAMPTZ,
            finished_at TIMESTAMPTZ,
            next_retry_at TIMESTAMPTZ,
            checkpoint JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            result JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            error_code TEXT,
            error_detail TEXT,
            cancelled_at TIMESTAMPTZ,
            cancelled_by UUID,
            budget_consumed INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_arun_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_arun_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_arun_schedule_fk
                FOREIGN KEY (tenant_id, schedule_id)
                REFERENCES intelligence.agent_schedules (tenant_id, id),
            CONSTRAINT intelligence_arun_status_chk CHECK (status IN ({run_sql})),
            CONSTRAINT intelligence_arun_attempt_chk CHECK (attempt >= 0)
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX intelligence_arun_active_uidx
        ON intelligence.agent_runs (tenant_id, schedule_id)
        WHERE status IN ('PENDING', 'LEASED', 'RUNNING')
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_arun_lease_idx
        ON intelligence.agent_runs (tenant_id, status, lease_expires_at)
        """
    )
    op.execute(
        f"""
        CREATE TABLE intelligence.knowledge_proposals (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            schedule_id UUID,
            run_id UUID,
            source_id UUID,
            target_kind TEXT NOT NULL,
            target_id UUID,
            proposed_revision JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            current_revision JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            provenance JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            content_hash TEXT,
            regression_status TEXT NOT NULL DEFAULT 'PENDING',
            regression_report JSONB NOT NULL DEFAULT '{{}}'::jsonb,
            status TEXT NOT NULL,
            author_subject TEXT NOT NULL,
            reviewer_subject TEXT,
            published_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_kprop_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_kprop_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_kprop_schedule_fk
                FOREIGN KEY (tenant_id, schedule_id)
                REFERENCES intelligence.agent_schedules (tenant_id, id),
            CONSTRAINT intelligence_kprop_run_fk
                FOREIGN KEY (tenant_id, run_id)
                REFERENCES intelligence.agent_runs (tenant_id, id),
            CONSTRAINT intelligence_kprop_source_fk
                FOREIGN KEY (tenant_id, source_id)
                REFERENCES intelligence.knowledge_sources (tenant_id, id),
            CONSTRAINT intelligence_kprop_status_chk CHECK (status IN ({proposal_sql})),
            CONSTRAINT intelligence_kprop_reg_chk CHECK (
                regression_status IN ({regression_sql})
            ),
            CONSTRAINT intelligence_kprop_publish_chk CHECK (
                published_at IS NULL OR status = 'PUBLISHED'
            ),
            CONSTRAINT intelligence_kprop_self_chk CHECK (
                reviewer_subject IS NULL OR reviewer_subject <> author_subject
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_kprop_status_idx
        ON intelligence.knowledge_proposals (tenant_id, status, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.feedback_labels (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            event_id UUID NOT NULL,
            assessment_id UUID,
            label TEXT NOT NULL,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_fbk_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_fbk_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_fbk_event_fk
                FOREIGN KEY (tenant_id, event_id)
                REFERENCES events.normalized (tenant_id, id),
            CONSTRAINT intelligence_fbk_label_chk CHECK (label IN (
                'TRUE_POSITIVE', 'FALSE_POSITIVE', 'TRUE_NEGATIVE',
                'FALSE_NEGATIVE', 'ABSTAIN_OK', 'UNKNOWN_OK'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX intelligence_fbk_event_idx
        ON intelligence.feedback_labels (tenant_id, event_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.replay_runs (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            schedule_id UUID,
            run_id UUID,
            scoring_profile_id TEXT NOT NULL,
            scoring_profile_version INT NOT NULL,
            mode TEXT NOT NULL DEFAULT 'SHADOW',
            status TEXT NOT NULL,
            scope JSONB NOT NULL DEFAULT '{}'::jsonb,
            metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            finished_at TIMESTAMPTZ,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_rpl_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_rpl_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_rpl_schedule_fk
                FOREIGN KEY (tenant_id, schedule_id)
                REFERENCES intelligence.agent_schedules (tenant_id, id),
            CONSTRAINT intelligence_rpl_run_fk
                FOREIGN KEY (tenant_id, run_id)
                REFERENCES intelligence.agent_runs (tenant_id, id),
            CONSTRAINT intelligence_rpl_mode_chk CHECK (mode = 'SHADOW'),
            CONSTRAINT intelligence_rpl_status_chk CHECK (status IN (
                'PENDING', 'RUNNING', 'SUCCEEDED', 'FAILED'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE intelligence.calibration_reports (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            replay_id UUID NOT NULL,
            bins JSONB NOT NULL DEFAULT '[]'::jsonb,
            brier_score NUMERIC(8,6),
            sample_size INT NOT NULL DEFAULT 0,
            holdout_split JSONB NOT NULL DEFAULT '{}'::jsonb,
            production_weights_changed BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT intelligence_cal_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT intelligence_cal_display UNIQUE (tenant_id, display_id),
            CONSTRAINT intelligence_cal_replay_fk
                FOREIGN KEY (tenant_id, replay_id)
                REFERENCES intelligence.replay_runs (tenant_id, id),
            CONSTRAINT intelligence_cal_weights_chk CHECK (
                production_weights_changed = false
            )
        )
        """
    )
    _force_rls("intelligence.display_counters", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.knowledge_sources", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.agent_schedules", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.agent_runs", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.knowledge_proposals", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.feedback_labels", writes="SELECT, INSERT")
    _force_rls("intelligence.replay_runs", writes="SELECT, INSERT, UPDATE")
    _force_rls("intelligence.calibration_reports", writes="SELECT, INSERT")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
