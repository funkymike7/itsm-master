"""Outbox shares the domain transaction; publisher drains heartbeat."""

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
from itsm_api.modules.outbox.publisher import MemoryBroker, publish_heartbeat, routing_key
from itsm_api.modules.outbox.service import HEARTBEAT_TYPE, enqueue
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


def test_write_and_outbox_share_transaction(
    api_client: TestClient,
    rsa_keys,
    app_conn: psycopg.Connection,
    migrated_database,
) -> None:
    key = f"outbox-probe-{uuid4()}"
    response = api_client.put(
        f"/api/v1/tenants/settings/{key}",
        headers={"Authorization": f"Bearer {_token(rsa_keys)}"},
        json={"value": {"outbox": True}},
    )
    assert response.status_code == 200, response.text

    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    setting = app_conn.execute(
        "SELECT 1 FROM tenant.settings WHERE key = %s",
        [key],
    ).fetchone()
    assert setting is not None
    row = app_conn.execute(
        """
        SELECT tenant_id, event_type, payload, published_at
        FROM integration.outbox
        WHERE event_type = 'audit.recorded'
        ORDER BY created_at DESC
        LIMIT 1
        """
    ).fetchone()
    assert row is not None
    assert row[0] == TENANT_ALPHA_ID
    assert row[1] == "audit.recorded"
    payload = row[2] if isinstance(row[2], dict) else json.loads(row[2])
    assert payload["tenant_id"] == str(TENANT_ALPHA_ID)
    assert row[3] is None


def test_failed_outbox_insert_rolls_back_write(
    api_client: TestClient,
    rsa_keys,
    monkeypatch: pytest.MonkeyPatch,
    app_conn: psycopg.Connection,
    migrated_database,
) -> None:
    def boom(*_args, **_kwargs):
        raise AuditWriteError("outbox insert failed")

    monkeypatch.setattr("itsm_api.modules.audit.service.enqueue", boom)
    key = f"outbox-fail-{uuid4()}"
    response = api_client.put(
        f"/api/v1/tenants/settings/{key}",
        headers={"Authorization": f"Bearer {_token(rsa_keys)}"},
        json={"value": {"outbox": False}},
    )
    assert response.status_code == 500
    assert response.json()["code"] == "audit_failed"
    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    leftover = app_conn.execute(
        "SELECT 1 FROM tenant.settings WHERE key = %s",
        [key],
    ).fetchone()
    assert leftover is None


def test_outbox_tenant_matches_row_not_payload(
    migrator_conn: psycopg.Connection,
    migrated_database,
) -> None:
    from sqlalchemy import create_engine

    engine = create_engine(os.environ["DATABASE_MIGRATOR_URL"])
    with engine.begin() as conn:
        enqueue(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_type="lab.tenant_probe",
            payload={"tenant_id": str(TENANT_BETA_ID)},
        )
    row = migrator_conn.execute(
        """
        SELECT tenant_id, payload->>'tenant_id'
        FROM integration.outbox
        WHERE event_type = 'lab.tenant_probe'
        ORDER BY created_at DESC
        LIMIT 1
        """
    ).fetchone()
    assert row is not None
    assert row[0] == TENANT_ALPHA_ID
    assert row[1] == str(TENANT_ALPHA_ID)


def test_publisher_delivers_heartbeat(
    migrator_conn: psycopg.Connection,
    migrated_database,
) -> None:
    migrator_conn.execute(
        "UPDATE integration.outbox SET published_at = NULL WHERE event_type = %s",
        [HEARTBEAT_TYPE],
    )
    migrator_conn.commit()
    broker = MemoryBroker()
    count = publish_heartbeat(publish=broker.publish)
    assert count >= 2
    types = [body["type"] for _, body in broker.published]
    assert HEARTBEAT_TYPE in types
    keys = [key for key, _ in broker.published]
    assert routing_key(TENANT_ALPHA_ID, HEARTBEAT_TYPE) in keys
    assert routing_key(TENANT_BETA_ID, HEARTBEAT_TYPE) in keys


@pytest.mark.skipif(os.environ.get("ITSM_LIVE_RABBITMQ") != "1", reason="set ITSM_LIVE_RABBITMQ=1")
def test_live_rabbitmq_heartbeat(migrated_database) -> None:
    assert os.environ.get("RABBITMQ_URL"), "RABBITMQ_URL is required for live outbox"
    from sqlalchemy import create_engine

    engine = create_engine(os.environ["DATABASE_MIGRATOR_URL"])
    with engine.begin() as conn:
        enqueue(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_type="lab.live_probe",
            payload={"live": True},
        )
    n = publish_heartbeat()
    assert n >= 1
