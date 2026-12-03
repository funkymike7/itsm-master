"""Event raw and normalized ingest, FORCE RLS. No fingerprint unique index.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-03

Unique (tenant_id, source, fingerprint) is deferred to ITSM-EVT-002.
Lab raw retention is keep-all; this revision does not add a purge job.
"""

from __future__ import annotations

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "events.display_counters",
    "events.raw",
    "events.normalized",
    "events.idempotency_keys",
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
    op.execute("GRANT USAGE ON SCHEMA events TO itsm_app")
    op.execute(
        """
        CREATE TABLE events.display_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE events.raw (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            payload JSONB NOT NULL,
            digest TEXT NOT NULL,
            received_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT events_raw_tenant_id UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE events.normalized (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            raw_id UUID NOT NULL,
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            event_class TEXT NOT NULL,
            severity TEXT NOT NULL,
            status TEXT NOT NULL,
            summary TEXT NOT NULL,
            resource JSONB NOT NULL DEFAULT '{}'::jsonb,
            labels JSONB NOT NULL DEFAULT '{}'::jsonb,
            metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
            fingerprint TEXT NOT NULL,
            observed_at TIMESTAMPTZ NOT NULL,
            received_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT events_n_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT events_n_display UNIQUE (tenant_id, display_id),
            CONSTRAINT events_n_raw_fk
                FOREIGN KEY (tenant_id, raw_id)
                REFERENCES events.raw (tenant_id, id),
            CONSTRAINT events_n_status_chk CHECK (status IN ('open', 'cleared')),
            CONSTRAINT events_n_severity_chk CHECK (severity IN (
                'critical', 'major', 'minor', 'warning', 'info'
            ))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX events_n_fingerprint_idx
        ON events.normalized (tenant_id, source, fingerprint)
        """
    )
    op.execute(
        """
        CREATE TABLE events.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            event_ids JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key)
        )
        """
    )
    for table in TABLES:
        if table == "events.raw":
            _force_rls(table, writes="SELECT, INSERT")
            op.execute("REVOKE UPDATE, DELETE ON events.raw FROM itsm_app")
        else:
            _force_rls(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS events.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS events.normalized")
    op.execute("DROP TABLE IF EXISTS events.raw")
    op.execute("DROP TABLE IF EXISTS events.display_counters")
    op.execute("REVOKE USAGE ON SCHEMA events FROM itsm_app")
