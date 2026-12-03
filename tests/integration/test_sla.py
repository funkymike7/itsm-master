"""SLA policies, calendars, timers from incident transitions, append-only breaches."""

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
    keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID, sub: str = "lab-alpha-agent"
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
    keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID, sub: str = "lab-alpha-agent"
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _post(client: TestClient, keys: RsaKeys, path: str, body: dict) -> object:
    headers = {**_auth(keys), "Idempotency-Key": f"idem-{uuid4().hex}"}
    return client.post(path, headers=headers, json=body)


POLICY = {
    "name": "Lab monitoring SLA",
    "service_id": "svc-lab-monitoring",
    "targets": {
        "P1": {"response_minutes": 15, "restore_minutes": 60},
        "P2": {"response_minutes": 30, "restore_minutes": 240},
    },
}

INCIDENT = {
    "summary": "Lab monitoring workload memory pressure",
    "source": "monitoring",
    "impact": "high",
    "urgency": "high",
    "service_id": "svc-lab-monitoring",
}


def test_timers_pause_met_revision_and_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    calendar = _post(
        api_client,
        rsa_keys,
        "/api/v1/sla/calendars",
        {
            "name": "Lab 24x7",
            "timezone": "America/Phoenix",
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert calendar.status_code == 201, calendar.text
    assert calendar.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    service_id = f"svc-lab-{uuid4().hex[:12]}"
    policy = _post(
        api_client,
        rsa_keys,
        "/api/v1/sla/policies",
        {**POLICY, "service_id": service_id, "calendar_id": calendar.json()["id"]},
    )
    assert policy.status_code == 201, policy.text
    policy_id = policy.json()["id"]
    first_rev = policy.json()["current_revision"]
    first_rev_id = policy.json()["revision"]["id"]

    incident = _post(
        api_client, rsa_keys, "/api/v1/incidents", {**INCIDENT, "service_id": service_id}
    )
    assert incident.status_code == 201, incident.text
    assert incident.json()["priority"] == "P2"
    incident_id = incident.json()["id"]

    timers = api_client.get(
        "/api/v1/sla/timers",
        headers=_auth(rsa_keys),
        params={"incident_id": incident_id},
    )
    assert timers.status_code == 200
    clocks = {row["clock_type"]: row for row in timers.json()["data"]}
    assert set(clocks) == {"response", "restore"}
    assert clocks["response"]["status"] == "running"
    assert clocks["restore"]["status"] == "running"
    assert clocks["response"]["policy_revision_id"] == first_rev_id
    assert clocks["response"]["target_seconds"] == 30 * 60

    classified = api_client.post(
        f"/api/v1/incidents/{incident_id}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "classified"},
    )
    assert classified.status_code == 200
    timers = api_client.get(
        "/api/v1/sla/timers",
        headers=_auth(rsa_keys),
        params={"incident_id": incident_id},
    )
    clocks = {row["clock_type"]: row for row in timers.json()["data"]}
    assert clocks["response"]["status"] == "met"
    assert clocks["restore"]["status"] == "running"

    for target in ("assigned", "investigating"):
        response = api_client.post(
            f"/api/v1/incidents/{incident_id}/transitions",
            headers=_auth(rsa_keys),
            json={"to": target},
        )
        assert response.status_code == 200, response.text
    paused = api_client.post(
        f"/api/v1/incidents/{incident_id}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "pending_customer", "reason": "waiting on lab owner"},
    )
    assert paused.status_code == 200
    timers = api_client.get(
        "/api/v1/sla/timers",
        headers=_auth(rsa_keys),
        params={"incident_id": incident_id},
    )
    clocks = {row["clock_type"]: row for row in timers.json()["data"]}
    assert clocks["restore"]["status"] == "paused"

    revised = api_client.post(
        f"/api/v1/sla/policies/{policy_id}/revisions",
        headers=_auth(rsa_keys),
        json={"targets": {"P2": {"response_minutes": 5, "restore_minutes": 10}}},
    )
    assert revised.status_code == 201, revised.text
    assert revised.json()["current_revision"] == first_rev + 1
    timers = api_client.get(
        "/api/v1/sla/timers",
        headers=_auth(rsa_keys),
        params={"incident_id": incident_id},
    )
    clocks = {row["clock_type"]: row for row in timers.json()["data"]}
    assert clocks["restore"]["policy_revision_id"] == first_rev_id
    assert clocks["restore"]["target_seconds"] == 240 * 60

    other = api_client.get(
        f"/api/v1/sla/policies/{policy_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404


def test_zero_target_breaches_and_outbox_audit(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    service_id = f"svc-breach-{uuid4().hex[:12]}"
    policy = _post(
        api_client,
        rsa_keys,
        "/api/v1/sla/policies",
        {
            "name": "Immediate breach",
            "service_id": service_id,
            "targets": {"P2": {"response_minutes": 0, "restore_minutes": 0}},
        },
    )
    assert policy.status_code == 201, policy.text
    incident = _post(
        api_client,
        rsa_keys,
        "/api/v1/incidents",
        {**INCIDENT, "service_id": service_id},
    )
    assert incident.status_code == 201
    timers = api_client.get(
        "/api/v1/sla/timers",
        headers=_auth(rsa_keys),
        params={"incident_id": incident.json()["id"]},
    )
    assert {row["status"] for row in timers.json()["data"]} == {"breached"}
    breaches = api_client.get("/api/v1/sla/breaches", headers=_auth(rsa_keys))
    assert breaches.status_code == 200
    assert len(breaches.json()["data"]) >= 2

    actions: set[str] = set()
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        events = api_client.get(
            "/api/v1/audit/events", headers=_auth(rsa_keys), params=params
        )
        body = events.json()
        actions.update(row["action"] for row in body["data"])
        cursor = body.get("next_cursor")
        if not cursor:
            break
    assert "sla.policy_created" in actions

    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        from itsm_api.tenancy import set_tenant_guc_psycopg

        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        types = {
            row[0]
            for row in conn.execute(
                "SELECT event_type FROM integration.outbox WHERE event_type = 'sla.breached'"
            ).fetchall()
        }
    assert "sla.breached" in types
