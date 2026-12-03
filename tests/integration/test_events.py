"""Event ingest: raw plus normalized. Dedup is unique per fingerprint."""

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


def _event(**overrides: object) -> dict:
    body = {
        "source": "synthetic_lab",
        "external_id": f"alert-{uuid4().hex[:12]}",
        "event_class": "alert",
        "severity": "critical",
        "status": "open",
        "summary": f"Lab ingest {uuid4().hex[:8]}",
        "resource": {"identity": "ci-lab-workload", "service_id": "svc-lab-monitoring"},
        "labels": {"cluster": "lab"},
        "metrics": {"memory_pct": 97},
    }
    body.update(overrides)
    return body


def test_ingest_idempotency_batch_tenant_and_no_incident(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    body = _event(tenant_id=str(TENANT_BETA_ID))
    key = f"idem-{uuid4().hex}"
    headers = {
        **_auth(rsa_keys, sub="service-account-monitoring"),
        "Idempotency-Key": key,
    }
    created = api_client.post("/api/v1/events", headers=headers, json=body)
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["tenant_id"] == str(TENANT_ALPHA_ID)
    assert payload["display_id"].startswith("EVT-")
    assert payload["raw_id"]
    assert payload["digest"]
    assert payload["fingerprint"]
    assert payload["status"] == "open"
    assert "raw" in payload
    event_id = payload["id"]

    replay = api_client.post("/api/v1/events", headers=headers, json=body)
    assert replay.status_code == 200
    assert replay.json()["id"] == event_id

    duplicate = api_client.post(
        "/api/v1/events",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={**body, "tenant_id": str(TENANT_BETA_ID)},
    )
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["id"] == event_id
    assert duplicate.json()["fingerprint"] == payload["fingerprint"]
    assert duplicate.json()["occurrence_count"] == 2

    listed = api_client.get(
        "/api/v1/events",
        headers=_auth(rsa_keys),
        params={"page[size]": "200"},
    )
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert event_id in ids
    assert duplicate.json()["id"] in ids

    other = api_client.get(
        f"/api/v1/events/{event_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404
    assert other.headers["content-type"].startswith("application/problem+json")

    hidden = api_client.get(
        "/api/v1/events",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert hidden.status_code == 200
    assert event_id not in {row["id"] for row in hidden.json()["data"]}

    batch = api_client.post(
        "/api/v1/events/batch",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={"events": [_event(), _event(severity="warning", status="cleared")]},
    )
    assert batch.status_code == 201, batch.text
    assert len(batch.json()["data"]) == 2
    assert {row["status"] for row in batch.json()["data"]} == {"open", "cleared"}

    group = api_client.get(
        f"/api/v1/events/groups/{payload['correlation_group_id']}",
        headers=_auth(rsa_keys),
    )
    assert group.status_code == 200, group.text
    incident_id = group.json()["incident_id"]
    assert incident_id
    incident = api_client.get(f"/api/v1/incidents/{incident_id}", headers=_auth(rsa_keys))
    assert incident.status_code == 200
    related = {row["id"] for row in incident.json()["related_events"]}
    assert payload["id"] in related

    invalid = api_client.post(
        "/api/v1/events",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={"summary": "missing required fields"},
    )
    assert invalid.status_code == 400
    assert invalid.headers["content-type"].startswith("application/problem+json")
    assert invalid.json()["code"] == "invalid_request"

    actions: set[str] = set()
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        events = api_client.get(
            "/api/v1/audit/events", headers=_auth(rsa_keys), params=params
        )
        body_events = events.json()
        actions.update(row["action"] for row in body_events["data"])
        cursor = body_events.get("next_cursor")
        if not cursor:
            break
    assert "event.received" in actions

    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        from itsm_api.tenancy import set_tenant_guc_psycopg

        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        types = {
            row[0]
            for row in conn.execute(
                "SELECT event_type FROM integration.outbox WHERE event_type = 'event.received'"
            ).fetchall()
        }
        raw_count = conn.execute("SELECT count(*) FROM events.raw").fetchone()
        norm_count = conn.execute("SELECT count(*) FROM events.normalized").fetchone()
    assert "event.received" in types
    assert raw_count is not None and raw_count[0] >= 4
    assert norm_count is not None and norm_count[0] < raw_count[0]
