"""Create application schemas and verify bootstrap roles.

Revision ID: 0001
Revises:
Create Date: 2026-12-03

Roles itsm_migrator (BYPASSRLS) and itsm_app (NOBYPASSRLS) are created by
infrastructure/docker/postgres/init.sh as the PostgreSQL superuser. This
revision fails closed if those roles are missing or if itsm_app can bypass RLS.
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None

APP_SCHEMAS = ("identity", "tenant", "audit", "integration", "platform")
RESERVED_SCHEMAS = (
    "incident",
    "problem",
    "change",
    "request",
    "catalog",
    "cmdb",
    "knowledge",
    "automation",
    "approval",
    "ai",
    "events",
    "sla",
    "reporting",
)


def upgrade() -> None:
    conn = op.get_bind()
    app = conn.execute(
        text("SELECT rolname, rolbypassrls, rolsuper FROM pg_roles WHERE rolname = 'itsm_app'")
    ).mappings().first()
    if app is None:
        raise RuntimeError("itsm_app role is missing; run infrastructure/docker/postgres/init.sh")
    if app["rolbypassrls"] or app["rolsuper"]:
        raise RuntimeError("itsm_app must be NOBYPASSRLS and not superuser")

    migrator = conn.execute(
        text("SELECT rolname, rolbypassrls FROM pg_roles WHERE rolname = 'itsm_migrator'")
    ).mappings().first()
    if migrator is None:
        raise RuntimeError(
            "itsm_migrator role is missing; run infrastructure/docker/postgres/init.sh"
        )
    if not migrator["rolbypassrls"]:
        raise RuntimeError("itsm_migrator must have BYPASSRLS for lab migrations and seed")

    for schema in (*APP_SCHEMAS, *RESERVED_SCHEMAS):
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema} AUTHORIZATION itsm_migrator")
        op.execute(f"REVOKE ALL ON SCHEMA {schema} FROM PUBLIC")
        op.execute(f"REVOKE ALL ON SCHEMA {schema} FROM itsm_app")

    for schema in ("identity", "tenant", "audit", "integration"):
        op.execute(f"GRANT USAGE ON SCHEMA {schema} TO itsm_app")

    op.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA public TO itsm_migrator")


def downgrade() -> None:
    # Lab-only: drop bounded-context schemas. Do not drop login roles.
    for schema in (*RESERVED_SCHEMAS, "identity", "tenant", "audit", "integration"):
        op.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
