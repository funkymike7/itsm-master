"""FORCE RLS catalog for every tenant-owned table (ITSM-ISO-001)."""

from __future__ import annotations

import os

import psycopg
import pytest
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.tenancy import set_tenant_guc_psycopg

pytestmark = pytest.mark.integration

REQUIRED_TABLES = (
    "tenant.tenants",
    "tenant.settings",
    "identity.users",
    "audit.events",
    "integration.outbox",
    "integration.inbox",
    "knowledge.embeddings",
    "ai.invocations",
    "automation.executions",
    "approval.decisions",
    "reporting.improvements",
)

CATALOG_SQL = """
SELECT n.nspname || '.' || c.relname AS table_name,
       c.relrowsecurity,
       c.relforcerowsecurity
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_attribute a ON a.attrelid = c.oid
WHERE c.relkind = 'r'
  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
  AND a.attname = 'tenant_id'
  AND a.attnum > 0
  AND NOT a.attisdropped
ORDER BY 1
"""


@pytest.fixture
def app_conn(migrated_database):
    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        yield conn


@pytest.fixture
def migrator_conn(migrated_database):
    url = sqlalchemy_to_psycopg(os.environ["DATABASE_MIGRATOR_URL"])
    with psycopg.connect(url) as conn:
        yield conn


def _catalog(conn: psycopg.Connection) -> list[tuple[str, bool, bool]]:
    return list(conn.execute(CATALOG_SQL).fetchall())


def test_every_tenant_id_table_has_force_rls(migrator_conn: psycopg.Connection) -> None:
    rows = _catalog(migrator_conn)
    names = [table for table, _enabled, _forced in rows]
    assert names, "catalog is empty; tenant_id columns were not found"
    missing = [name for name in REQUIRED_TABLES if name not in names]
    assert missing == [], f"required tables missing from catalog: {missing}"
    for table_name, enabled, forced in rows:
        assert enabled is True, table_name
        assert forced is True, table_name


def test_app_role_no_bypassrls(app_conn: psycopg.Connection) -> None:
    row = app_conn.execute(
        """
        SELECT rolbypassrls, rolsuper
        FROM pg_roles
        WHERE rolname = current_user
        """
    ).fetchone()
    assert row is not None
    assert row[0] is False
    assert row[1] is False
    assert app_conn.execute("SELECT current_user").fetchone()[0] == "itsm_app"


def test_empty_guc_hides_embeddings_outbox_and_invocations(
    app_conn: psycopg.Connection,
) -> None:
    app_conn.execute("SELECT set_config('app.tenant_id', '', true)")
    assert app_conn.execute("SELECT count(*) FROM knowledge.embeddings").fetchone()[0] == 0
    assert app_conn.execute("SELECT count(*) FROM integration.outbox").fetchone()[0] == 0
    assert app_conn.execute("SELECT count(*) FROM ai.invocations").fetchone()[0] == 0
    assert app_conn.execute("SELECT count(*) FROM automation.executions").fetchone()[0] == 0
    assert app_conn.execute("SELECT count(*) FROM audit.events").fetchone()[0] == 0


def test_alpha_cannot_select_beta_embeddings(app_conn: psycopg.Connection) -> None:
    set_tenant_guc_psycopg(app_conn, TENANT_BETA_ID)
    beta_count = app_conn.execute("SELECT count(*) FROM knowledge.embeddings").fetchone()[0]
    assert beta_count >= 1, "seed must create beta embeddings for this isolation proof"

    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    tenants = {
        row[0]
        for row in app_conn.execute("SELECT DISTINCT tenant_id FROM knowledge.embeddings")
    }
    assert TENANT_ALPHA_ID in tenants
    assert TENANT_BETA_ID not in tenants
    alpha_count = app_conn.execute("SELECT count(*) FROM knowledge.embeddings").fetchone()[0]
    assert alpha_count >= 1


def test_alpha_cannot_select_beta_outbox(app_conn: psycopg.Connection) -> None:
    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    tenants = {
        row[0] for row in app_conn.execute("SELECT DISTINCT tenant_id FROM integration.outbox")
    }
    assert TENANT_BETA_ID not in tenants
    assert TENANT_ALPHA_ID in tenants


def test_alpha_cannot_select_beta_invocations(app_conn: psycopg.Connection) -> None:
    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    tenants = {
        row[0] for row in app_conn.execute("SELECT DISTINCT tenant_id FROM ai.invocations")
    }
    assert TENANT_BETA_ID not in tenants
