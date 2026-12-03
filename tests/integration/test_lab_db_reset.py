"""ITSM-FIX-001: second pytest on the same itsm DB must not 409."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from tests.conftest import reset_tenant_owned_tables, sqlalchemy_to_psycopg

from itsm_api.devseed import seed
from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"
ROOT = Path(__file__).resolve().parents[2]
STABLE_CMDB_EXTERNAL_ID = "svc-lab-monitoring"
LINUX_FAILURE_ID = "ci-lab-linux-failure"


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
    email = (
        "beta.agent@lab.itsm.local" if tenant_id == TENANT_BETA_ID else "alpha.agent@lab.itsm.local"
    )
    return jwt.encode(
        {
            "sub": sub,
            "email": email,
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


def _auth(keys: RsaKeys) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys)}"}


def _migrator_url() -> str:
    return os.environ["DATABASE_MIGRATOR_URL"]


def _create_cmdb_item(api_client: TestClient, rsa_keys: RsaKeys):
    return api_client.post(
        "/api/v1/cmdb/items",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"cmdb-{uuid4().hex}"},
        json={
            "name": "lab-monitoring",
            "ci_class": "business_service",
            "source": "manual",
            "external_id": STABLE_CMDB_EXTERNAL_ID,
            "environment": "lab",
            "owner": "platform",
            "lifecycle": "in_service",
        },
    )


def _create_linux_target(api_client: TestClient, rsa_keys: RsaKeys):
    connector = api_client.post(
        "/api/v1/connectors",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"lnx-{uuid4().hex}"},
        json={"platform": "linux", "mode": "mock"},
    )
    assert connector.status_code == 201, connector.text
    return api_client.post(
        "/api/v1/targets",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"lnx-tgt-{uuid4().hex}"},
        json={
            "target_id": LINUX_FAILURE_ID,
            "connector_id": connector.json()["id"],
            "environment": "lab",
        },
    )


@pytest.mark.unit
def test_compose_adr_and_setup_match_frozen_list() -> None:
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "FOUND-004" not in compose
    assert "FOUND-006" not in compose
    assert "connectors" in compose
    assert "COMPOSE_PROFILES=connectors" in compose

    adr = (ROOT / "docs/adr/0003-lab-compose-profiles.md").read_text(encoding="utf-8")
    assert "`postgres`, `keycloak`, `rabbitmq`, `api`, `web`" in adr
    assert "Valkey is **not** deployed" in adr or "Valkey is **not** in" in adr
    assert "**on** (web/keycloak/broker" not in adr

    setup = (ROOT / "docs/runbooks/setup.md").read_text(encoding="utf-8")
    assert "/metrics" in setup
    assert "loopback" in setup.lower()
    assert "production scrape" in setup.lower()
    assert "must use auth" in setup.lower()

    catalog = (ROOT / "docs/pilot-gap-catalog.md").read_text(encoding="utf-8")
    for frozen in (
        "FIX-PYTEST-DIRTY-DB",
        "FIX-ADR0003-COMPOSE-DRIFT",
        "FIX-COMPOSE-COMMENTS",
        "FIX-SETUP-METRICS-DOC",
    ):
        assert frozen in catalog
        assert f"`{frozen}`" in catalog
    assert "closed-by-FIX-001" in catalog


@pytest.mark.integration
def test_reset_and_seed_allows_stable_unique_keys_twice(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    migrator = _migrator_url()
    reset_tenant_owned_tables(migrator)
    seed(migrator)

    first_item = _create_cmdb_item(api_client, rsa_keys)
    assert first_item.status_code == 201, first_item.text
    conflict_item = _create_cmdb_item(api_client, rsa_keys)
    assert conflict_item.status_code == 409, conflict_item.text

    first_target = _create_linux_target(api_client, rsa_keys)
    assert first_target.status_code == 201, first_target.text
    conflict_target = _create_linux_target(api_client, rsa_keys)
    assert conflict_target.status_code == 409, conflict_target.text

    reset_tenant_owned_tables(migrator)
    seed(migrator)

    second_item = _create_cmdb_item(api_client, rsa_keys)
    assert second_item.status_code == 201, second_item.text
    second_target = _create_linux_target(api_client, rsa_keys)
    assert second_target.status_code == 201, second_target.text


@pytest.mark.integration
def test_reset_keeps_alembic_rls_and_app_cannot_truncate(
    migrated_database: None,
) -> None:
    migrator = _migrator_url()
    reset_tenant_owned_tables(migrator)
    seed(migrator)

    with psycopg.connect(sqlalchemy_to_psycopg(migrator)) as conn:
        version = conn.execute("SELECT version_num FROM platform.schema_migrations").fetchone()
        assert version is not None
        assert version[0]
        forced = conn.execute(
            """
            SELECT c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'incident' AND c.relname = 'incidents'
            """
        ).fetchone()
        assert forced is not None
        assert forced[0] is True
        bypass = conn.execute(
            """
            SELECT rolbypassrls FROM pg_roles WHERE rolname = 'itsm_app'
            """
        ).fetchone()
        assert bypass is not None
        assert bypass[0] is False

    app_url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(app_url) as app_conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            app_conn.execute("TRUNCATE tenant.tenants")
