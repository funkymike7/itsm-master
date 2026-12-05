"""UCEM adapter on POST /events. OpenAPI stays 0.9.0-phase9. No Execute."""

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

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app
from itsm_api.modules.events.types import fingerprint

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"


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

    def fake_jwks() -> dict:
        return {"keys": [rsa_keys.jwk]}

    monkeypatch.setattr("itsm_api.deps.fetch_jwks", fake_jwks)
    return TestClient(app)


pytestmark = pytest.mark.integration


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


def test_ucem_ingest_persists_extensions_and_ignores_body_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    episode = uuid4()
    external_id = f"alert-{uuid4().hex[:12]}"
    resource = {"identity": "ci-lab-workload", "service_id": "svc-lab-monitoring"}
    body = {
        "source": "synthetic_lab",
        "external_event_id": external_id,
        "event_class": "alert",
        "severity": "MAJOR",
        "short_description": "PostgreSQL connection exhaustion",
        "event_timestamp": "2026-12-04T21:30:00Z",
        "host": "db-prod-01",
        "instance": "customerdb",
        "metric": "Active connections",
        "metric_value": 198,
        "metric_unit": "connections",
        "error_code": "53300",
        "error_namespace": "SQLSTATE",
        "platform": "PostgreSQL",
        "schema_version": "1.0.0",
        "condition_state": "ACTIVE",
        "episode_id": str(episode),
        "resource": resource,
        "tenant_id": str(TENANT_BETA_ID),
    }
    created = api_client.post(
        "/api/v1/events",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json=body,
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["tenant_id"] == str(TENANT_ALPHA_ID)
    assert payload["external_id"] == external_id
    assert payload["summary"] == "PostgreSQL connection exhaustion"
    assert payload["severity"] == "major"
    assert payload["status"] == "open"
    assert payload["episode_id"] == str(episode)
    assert payload["extensions"]["error_code"] == "53300"
    assert payload["extensions"]["source_severity"] == "MAJOR"
    assert payload["labels"]["error_code"] == "53300"
    assert payload["labels"]["host"] == "db-prod-01"
    assert payload["metrics"]["value"] == 198
    assert payload["resource"] == resource
    assert payload["condition_fingerprint"]
    assert payload["fingerprint"] == fingerprint(
        source="synthetic_lab",
        external_id=external_id,
        event_class="alert",
        resource=resource,
    )

    replay_body = {
        "source": "synthetic_lab",
        "external_id": external_id,
        "event_class": "alert",
        "severity": "major",
        "summary": "PostgreSQL connection exhaustion",
        "resource": resource,
        "tenant_id": str(TENANT_BETA_ID),
    }
    duplicate = api_client.post(
        "/api/v1/events",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json=replay_body,
    )
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["id"] == payload["id"]
    assert duplicate.json()["occurrence_count"] == 2
    assert duplicate.json()["fingerprint"] == payload["fingerprint"]

    hidden = api_client.get(
        f"/api/v1/events/{payload['id']}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert hidden.status_code == 404

    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        from itsm_api.tenancy import set_tenant_guc_psycopg

        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        row = conn.execute(
            """
            SELECT condition_fingerprint, episode_id, extensions->>'error_code'
            FROM events.normalized WHERE id = %s
            """,
            (payload["id"],),
        ).fetchone()
        beta = conn.execute(
            "SELECT count(*) FROM events.normalized WHERE tenant_id = %s",
            (str(TENANT_BETA_ID),),
        ).fetchone()
    assert row is not None
    assert row[0] == payload["condition_fingerprint"]
    assert str(row[1]) == str(episode)
    assert row[2] == "53300"
    assert beta is not None and beta[0] == 0
