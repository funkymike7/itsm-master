"""Cross-tenant denial: fails without RLS, passes with FORCE RLS (FOUND-001)."""

from __future__ import annotations

import os

import psycopg
import pytest
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.tenancy import set_tenant_guc_psycopg

TENANT_OWNED_TABLES = ("tenant.tenants", "tenant.settings", "identity.users")


pytestmark = pytest.mark.integration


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


def _slugs(conn: psycopg.Connection) -> set[str]:
    rows = conn.execute("SELECT slug FROM tenant.tenants ORDER BY slug").fetchall()
    return {row[0] for row in rows}


def _emails(conn: psycopg.Connection) -> set[str]:
    rows = conn.execute("SELECT email FROM identity.users ORDER BY email").fetchall()
    return {row[0] for row in rows}


def test_migrator_sees_both_synthetic_tenants(migrator_conn: psycopg.Connection) -> None:
    assert _slugs(migrator_conn) == {"tenant-alpha", "tenant-beta"}
    assert "alpha.agent@lab.itsm.local" in _emails(migrator_conn)
    assert "beta.agent@lab.itsm.local" in _emails(migrator_conn)


def test_app_role_no_bypassrls(app_conn: psycopg.Connection) -> None:
    row = app_conn.execute(
        """
        SELECT rolbypassrls, rolsuper, rolcreatedb, rolcreaterole
        FROM pg_roles
        WHERE rolname = current_user
        """
    ).fetchone()
    assert row is not None
    assert row[0] is False
    assert row[1] is False
    assert row[2] is False
    assert row[3] is False
    assert app_conn.execute("SELECT current_user").fetchone()[0] == "itsm_app"


def test_rls_forced_on_tenant_owned_tables(migrator_conn: psycopg.Connection) -> None:
    rows = migrator_conn.execute(
        """
        SELECT n.nspname || '.' || c.relname AS table_name, c.relrowsecurity, c.relforcerowsecurity
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE (n.nspname, c.relname) IN (
            ('tenant', 'tenants'),
            ('tenant', 'settings'),
            ('identity', 'users')
        )
        ORDER BY 1
        """
    ).fetchall()
    assert len(rows) == 3
    for table_name, enabled, forced in rows:
        assert enabled is True, table_name
        assert forced is True, table_name


def test_fail_closed_without_tenant_guc(app_conn: psycopg.Connection) -> None:
    app_conn.execute("SELECT set_config('app.tenant_id', '', true)")
    assert _slugs(app_conn) == set()
    assert _emails(app_conn) == set()


def test_alpha_cannot_select_beta_rows(app_conn: psycopg.Connection) -> None:
    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    assert _slugs(app_conn) == {"tenant-alpha"}
    emails = _emails(app_conn)
    assert emails == {
        "alpha.agent@lab.itsm.local",
        "alpha.admin@lab.itsm.local",
    }
    assert "beta.agent@lab.itsm.local" not in emails


def test_beta_cannot_select_alpha_rows(app_conn: psycopg.Connection) -> None:
    set_tenant_guc_psycopg(app_conn, TENANT_BETA_ID)
    assert _slugs(app_conn) == {"tenant-beta"}
    assert _emails(app_conn) == {"beta.agent@lab.itsm.local"}


def test_cross_tenant_denial_fails_without_rls_then_passes_with_rls(
    migrated_database,
) -> None:
    """Red/green proof required by FOUND-001.

    Without RLS, itsm_app would read both tenants (the failing observation).
    With ENABLE + FORCE RLS, tenant-alpha cannot SELECT tenant-beta.

    Uses short-lived connections so ALTER TABLE is not blocked by an open
    app-role transaction on the same tables.
    """
    app_url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    migrator_url = sqlalchemy_to_psycopg(os.environ["DATABASE_MIGRATOR_URL"])
    with psycopg.connect(migrator_url) as migrator_conn:
        migrator_conn.execute("SET lock_timeout = '5s'")
        try:
            for table in TENANT_OWNED_TABLES:
                migrator_conn.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
            migrator_conn.commit()
            with psycopg.connect(app_url) as app_conn:
                set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
                leaked = _slugs(app_conn)
                assert leaked == {
                    "tenant-alpha",
                    "tenant-beta",
                }, "fixture is insufficient if disabling RLS does not leak both tenants"
        finally:
            for table in TENANT_OWNED_TABLES:
                migrator_conn.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
                migrator_conn.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            migrator_conn.commit()

    with psycopg.connect(app_url) as app_conn:
        set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
        denied = _slugs(app_conn)
        assert denied == {"tenant-alpha"}
        assert "tenant-beta" not in denied
        assert "beta.agent@lab.itsm.local" not in _emails(app_conn)


def test_reserved_schemas_have_no_usage_for_app(app_conn: psycopg.Connection) -> None:
    for schema in (
        "incident",
        "problem",
        "change",
        "request",
        "catalog",
        "cmdb",
        "sla",
        "events",
        "ai",
        "knowledge",
        "automation",
        "approval",
    ):
        granted = app_conn.execute(
            "SELECT has_schema_privilege('itsm_app', %s, 'USAGE')", (schema,)
        ).fetchone()
        assert granted is not None
        assert granted[0] is True, schema
    for schema in ("reporting",):
        row = app_conn.execute(
            "SELECT has_schema_privilege('itsm_app', %s, 'USAGE')", (schema,)
        ).fetchone()
        assert row is not None
        assert row[0] is False, schema


def test_app_cannot_truncate_tenant_tables(app_conn: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app_conn.execute("TRUNCATE tenant.tenants")
