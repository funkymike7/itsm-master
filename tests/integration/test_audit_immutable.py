"""Append-only audit: mutating writes, UPDATE/DELETE denied, fail-closed rollback."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.tenancy import set_tenant_guc_psycopg

pytestmark = pytest.mark.integration

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"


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


@pytest.fixture
def rsa_keys():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "lab-test-key"
    jwk["alg"] = "RS256"
    jwk["use"] = "sig"
    return private_key, jwk


@pytest.fixture
def api_client(monkeypatch: pytest.MonkeyPatch, rsa_keys) -> TestClient:
    _private, jwk = rsa_keys
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv(
        "OIDC_JWKS_URL",
        "http://127.0.0.1:8080/realms/itsm/protocol/openid-connect/certs",
    )
    monkeypatch.setattr("itsm_api.deps.fetch_jwks", lambda: {"keys": [jwk]})
    return TestClient(app)


def _token(rsa_keys, *, tenant_id: UUID = TENANT_ALPHA_ID) -> str:
    private_key, _jwk = rsa_keys
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": "lab-alpha-agent",
            "email": "alpha.agent@lab.itsm.local",
            "tenant_id": str(tenant_id),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=5)).timestamp()),
            "realm_access": {"roles": ["engineer"]},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "lab-test-key"},
    )


def _auth(rsa_keys, *, tenant_id: UUID = TENANT_ALPHA_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(rsa_keys, tenant_id=tenant_id)}"}


def test_rls_forced_on_audit_events(migrator_conn: psycopg.Connection) -> None:
    row = migrator_conn.execute(
        """
        SELECT c.relrowsecurity, c.relforcerowsecurity
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'audit' AND c.relname = 'events'
        """
    ).fetchone()
    assert row is not None
    assert row[0] is True
    assert row[1] is True


def test_app_has_insert_select_not_update_delete(migrator_conn: psycopg.Connection) -> None:
    rows = migrator_conn.execute(
        """
        SELECT privilege_type
        FROM information_schema.role_table_grants
        WHERE grantee = 'itsm_app'
          AND table_schema = 'audit'
          AND table_name = 'events'
        """
    ).fetchall()
    privileges = {row[0] for row in rows}
    assert "SELECT" in privileges
    assert "INSERT" in privileges
    assert "UPDATE" not in privileges
    assert "DELETE" not in privileges
    assert "TRUNCATE" not in privileges


def test_seed_wrote_platform_seeded(migrator_conn: psycopg.Connection) -> None:
    rows = migrator_conn.execute(
        "SELECT tenant_id, action FROM audit.events WHERE action = 'platform.seeded'"
    ).fetchall()
    tenants = {row[0] for row in rows}
    assert TENANT_ALPHA_ID in tenants
    assert TENANT_BETA_ID in tenants


def test_mutating_call_writes_audit(
    api_client: TestClient,
    rsa_keys,
    migrated_database,
) -> None:
    key = f"audit-probe-{uuid4()}"
    response = api_client.put(
        f"/api/v1/tenants/settings/{key}",
        headers=_auth(rsa_keys),
        json={"value": {"ok": True}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["key"] == key
    assert body["value"] == {"ok": True}

    rows: list[dict] = []
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        events = api_client.get(
            "/api/v1/audit/events", headers=_auth(rsa_keys), params=params
        )
        assert events.status_code == 200
        payload = events.json()
        rows.extend(payload["data"])
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    actions = [row["action"] for row in rows]
    assert "settings.update" in actions
    assert "platform.seeded" in actions
    assert all(row["tenant_id"] == str(TENANT_ALPHA_ID) for row in rows)
    assert str(TENANT_BETA_ID) not in {row["tenant_id"] for row in rows}


def test_app_cannot_update_or_delete_audit(app_conn: psycopg.Connection) -> None:
    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    count = app_conn.execute("SELECT count(*) FROM audit.events").fetchone()
    assert count is not None and count[0] >= 1
    with pytest.raises(psycopg.Error) as updated:
        app_conn.execute("UPDATE audit.events SET summary = 'tampered'")
    app_conn.rollback()
    assert updated.value.sqlstate == "42501"
    assert "permission denied" in str(updated.value).lower() or "append-only" in str(
        updated.value
    )

    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    with pytest.raises(psycopg.Error) as deleted:
        app_conn.execute("DELETE FROM audit.events")
    app_conn.rollback()
    assert deleted.value.sqlstate == "42501"
    assert "permission denied" in str(deleted.value).lower() or "append-only" in str(
        deleted.value
    )


def test_trigger_blocks_update_even_for_migrator(migrator_conn: psycopg.Connection) -> None:
    with pytest.raises(psycopg.Error) as updated:
        migrator_conn.execute("UPDATE audit.events SET summary = 'tampered'")
    migrator_conn.rollback()
    assert "append-only" in str(updated.value)


def test_failed_audit_insert_rolls_back_write(app_conn: psycopg.Connection) -> None:
    key = f"fail-closed-{uuid4()}"
    setting_id = uuid4()
    with pytest.raises(psycopg.Error):
        with app_conn.transaction():
            set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
            app_conn.execute(
                """
                INSERT INTO tenant.settings (
                    id, tenant_id, key, value_json,
                    created_at, created_by, updated_at, updated_by, record_version
                )
                VALUES (
                    %s, %s, %s, '{}'::jsonb,
                    now(), %s, now(), %s, 1
                )
                """,
                [
                    setting_id,
                    TENANT_ALPHA_ID,
                    key,
                    TENANT_ALPHA_ID,
                    TENANT_ALPHA_ID,
                ],
            )
            app_conn.execute(
                """
                INSERT INTO audit.events (
                    id, tenant_id, actor, action, resource_type,
                    occurred_at, created_at, created_by
                )
                VALUES (
                    %s, %s, 'lab-alpha-agent', NULL, 'tenant.settings',
                    now(), now(), %s
                )
                """,
                [uuid4(), TENANT_ALPHA_ID, TENANT_ALPHA_ID],
            )
    remaining = app_conn.execute(
        "SELECT 1 FROM tenant.settings WHERE key = %s",
        [key],
    ).fetchone()
    assert remaining is None


def test_http_audit_failure_rolls_back_setting(
    api_client: TestClient,
    rsa_keys,
    monkeypatch: pytest.MonkeyPatch,
    app_conn: psycopg.Connection,
    migrated_database,
) -> None:
    def boom(*_args, **_kwargs):
        raise AuditWriteError("jwks lab fixture")

    monkeypatch.setattr("itsm_api.modules.audit.service.record_event", boom)
    key = f"http-fail-{uuid4()}"
    response = api_client.put(
        f"/api/v1/tenants/settings/{key}",
        headers=_auth(rsa_keys),
        json={"value": {"ok": False}},
    )
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "audit_failed"

    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    leftover = app_conn.execute(
        "SELECT 1 FROM tenant.settings WHERE key = %s",
        [key],
    ).fetchone()
    assert leftover is None
