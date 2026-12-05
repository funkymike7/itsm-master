"""Dump itsm, restore into itsm_restore, re-check isolation and incidents GET."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from tests.ci.restore_drill import (
    RESTORE_DB,
    RestoreError,
    drop_destination,
    dump_and_restore,
    with_dbname,
)
from tests.conftest import sqlalchemy_to_psycopg
from tests.integration.test_rls_catalog import CATALOG_SQL, REQUIRED_TABLES

from itsm_api.config import get_settings
from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app
from itsm_api.tenancy import set_tenant_guc_psycopg

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"

INCIDENT_BODY = {
    "summary": "Lab restore-drill marker",
    "source": "monitoring",
    "impact": "low",
    "urgency": "low",
    "service_id": "svc-lab-monitoring",
}

pytestmark = pytest.mark.integration


@dataclass(frozen=True)
class RsaKeys:
    private_key: object
    jwk: dict
    kid: str = "lab-test-key"


@pytest.fixture(scope="module")
def rsa_keys() -> RsaKeys:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "lab-test-key"
    jwk["alg"] = "RS256"
    jwk["use"] = "sig"
    return RsaKeys(private_key=private_key, jwk=jwk)


@pytest.fixture
def api_client(monkeypatch: pytest.MonkeyPatch, rsa_keys: RsaKeys) -> TestClient:
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv(
        "OIDC_JWKS_URL",
        "http://127.0.0.1:8080/realms/itsm/protocol/openid-connect/certs",
    )
    monkeypatch.setattr("itsm_api.deps.fetch_jwks", lambda: {"keys": [rsa_keys.jwk]})
    return TestClient(app)


def _token(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": sub,
            "email": "alpha.agent@lab.itsm.local",
            "tenant_id": str(tenant_id),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=5)).timestamp()),
            "realm_access": {"roles": ["engineer"]},
        },
        keys.private_key,  # type: ignore[arg-type]
        algorithm="RS256",
        headers={"kid": keys.kid},
    )


def _auth(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _retarget_engine(url: str) -> None:
    import itsm_api.db as dbmod

    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    engine = dbmod._engine
    dbmod._engine = None
    dbmod.SessionLocal = None
    if engine is not None:
        engine.dispose()


def _list_incident_ids(client: TestClient, headers: dict[str, str]) -> set[str]:
    """Walk GET /incidents pages. Demo seed exceeds the default first page."""
    ids: set[str] = set()
    cursor: str | None = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        listed = client.get("/api/v1/incidents", headers=headers, params=params)
        assert listed.status_code == 200, listed.text
        payload = listed.json()
        ids.update(row["id"] for row in payload["data"])
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    return ids


def test_dump_restore_keeps_isolation_and_incidents_list(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = api_client.post(
        "/api/v1/incidents",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json=INCIDENT_BODY,
    )
    assert created.status_code == 201, created.text
    incident_id = created.json()["id"]
    original_url = os.environ["DATABASE_URL"]

    try:
        dump_and_restore()
    except RestoreError as exc:
        pytest.fail(str(exc))

    restore_app = with_dbname(original_url, RESTORE_DB)
    restore_migrator = with_dbname(os.environ["DATABASE_MIGRATOR_URL"], RESTORE_DB)
    try:
        with psycopg.connect(sqlalchemy_to_psycopg(restore_migrator)) as migrator:
            rows = list(migrator.execute(CATALOG_SQL).fetchall())
            names = [table for table, _enabled, _forced in rows]
            missing = [name for name in REQUIRED_TABLES if name not in names]
            assert missing == [], missing
            for table_name, enabled, forced in rows:
                assert enabled is True, table_name
                assert forced is True, table_name

        with psycopg.connect(sqlalchemy_to_psycopg(restore_app)) as app_conn:
            role = app_conn.execute(
                "SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
            assert role is not None
            assert role[0] is False
            assert role[1] is False
            app_conn.execute("SELECT set_config('app.tenant_id', '', true)")
            assert app_conn.execute("SELECT count(*) FROM incident.incidents").fetchone()[0] == 0
            set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
            alpha_ids = {
                str(row[0])
                for row in app_conn.execute("SELECT id FROM incident.incidents")
            }
            assert incident_id in alpha_ids
            set_tenant_guc_psycopg(app_conn, TENANT_BETA_ID)
            beta_ids = {
                str(row[0])
                for row in app_conn.execute("SELECT id FROM incident.incidents")
            }
            assert incident_id not in beta_ids

        _retarget_engine(restore_app)
        alpha_http_ids = _list_incident_ids(api_client, _auth(rsa_keys))
        assert incident_id in alpha_http_ids
        beta_http_ids = _list_incident_ids(
            api_client,
            _auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
        )
        assert incident_id not in beta_http_ids
    finally:
        _retarget_engine(original_url)
        drop_destination(RESTORE_DB)
