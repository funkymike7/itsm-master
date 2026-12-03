"""Catalog offerings, service requests, work orders, FORCE RLS.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | None = None
depends_on: str | None = None

RLS_USING = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = (
    "catalog.display_counters",
    "catalog.offerings",
    "catalog.idempotency_keys",
    "request.request_counters",
    "request.work_order_counters",
    "request.requests",
    "request.work_orders",
    "request.idempotency_keys",
    "request.work_order_idempotency_keys",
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
    op.execute("GRANT USAGE ON SCHEMA catalog TO itsm_app")
    op.execute("GRANT USAGE ON SCHEMA request TO itsm_app")
    op.execute(
        """
        CREATE TABLE catalog.display_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE catalog.offerings (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT,
            owner TEXT NOT NULL,
            form_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
            schema_version INT NOT NULL DEFAULT 1,
            eligibility JSONB NOT NULL DEFAULT '{}'::jsonb,
            fulfillment_workflow JSONB NOT NULL DEFAULT '{"tasks":[]}'::jsonb,
            sla_target TEXT,
            requires_approval BOOLEAN NOT NULL DEFAULT FALSE,
            requires_entitlement BOOLEAN NOT NULL DEFAULT FALSE,
            entitlement_key TEXT,
            state TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT offerings_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT offerings_tenant_display UNIQUE (tenant_id, display_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE catalog.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            offering_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT catalog_idempotency_offering_fk
                FOREIGN KEY (tenant_id, offering_id)
                REFERENCES catalog.offerings (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE request.request_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE request.work_order_counters (
            tenant_id UUID PRIMARY KEY REFERENCES tenant.tenants (id),
            last_value INT NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE request.requests (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            offering_id UUID NOT NULL,
            offering_version INT NOT NULL,
            summary TEXT NOT NULL,
            form_values JSONB NOT NULL DEFAULT '{}'::jsonb,
            state TEXT NOT NULL,
            requester TEXT NOT NULL,
            entitlement_checked BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT requests_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT requests_tenant_display UNIQUE (tenant_id, display_id),
            CONSTRAINT requests_offering_fk
                FOREIGN KEY (tenant_id, offering_id)
                REFERENCES catalog.offerings (tenant_id, id)
        )
        """
    )
    op.execute(
        "CREATE INDEX requests_tenant_state_idx ON request.requests (tenant_id, state, id)"
    )
    op.execute(
        """
        CREATE TABLE request.work_orders (
            id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            display_id TEXT NOT NULL,
            request_id UUID NOT NULL,
            summary TEXT NOT NULL,
            state TEXT NOT NULL,
            assignee TEXT,
            depends_on_id UUID,
            blocked_reason TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            created_by UUID NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            updated_by UUID NOT NULL,
            record_version INT NOT NULL DEFAULT 1,
            PRIMARY KEY (id),
            CONSTRAINT work_orders_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT work_orders_tenant_display UNIQUE (tenant_id, display_id),
            CONSTRAINT work_orders_request_fk
                FOREIGN KEY (tenant_id, request_id)
                REFERENCES request.requests (tenant_id, id),
            CONSTRAINT work_orders_depends_fk
                FOREIGN KEY (tenant_id, depends_on_id)
                REFERENCES request.work_orders (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX work_orders_request_idx
        ON request.work_orders (tenant_id, request_id, id)
        """
    )
    op.execute(
        """
        CREATE TABLE request.idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            request_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT request_idempotency_fk
                FOREIGN KEY (tenant_id, request_id)
                REFERENCES request.requests (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE request.work_order_idempotency_keys (
            tenant_id UUID NOT NULL REFERENCES tenant.tenants (id),
            key TEXT NOT NULL,
            work_order_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, key),
            CONSTRAINT wo_idempotency_fk
                FOREIGN KEY (tenant_id, work_order_id)
                REFERENCES request.work_orders (tenant_id, id)
        )
        """
    )
    for table in TABLES:
        _force_rls(table)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS request.work_order_idempotency_keys")
    op.execute("DROP TABLE IF EXISTS request.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS request.work_orders")
    op.execute("DROP TABLE IF EXISTS request.requests")
    op.execute("DROP TABLE IF EXISTS request.work_order_counters")
    op.execute("DROP TABLE IF EXISTS request.request_counters")
    op.execute("DROP TABLE IF EXISTS catalog.idempotency_keys")
    op.execute("DROP TABLE IF EXISTS catalog.offerings")
    op.execute("DROP TABLE IF EXISTS catalog.display_counters")
    op.execute("REVOKE USAGE ON SCHEMA request FROM itsm_app")
    op.execute("REVOKE USAGE ON SCHEMA catalog FROM itsm_app")
