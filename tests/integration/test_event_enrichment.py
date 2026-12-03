"""Phase 3 exit: synthetic alert creates one enriched incident."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from itsm_api.lab import (
    SLICE_BUSINESS_EXTERNAL_ID,
    SLICE_BUSINESS_ID,
    SLICE_REVISION_ID,
    SLICE_WORKLOAD_EXTERNAL_ID,
    SLICE_WORKLOAD_ID,
    TENANT_ALPHA_ID,
    TENANT_BETA_ID,
)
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


def _post(client: TestClient, keys: RsaKeys, path: str, body: dict, **auth: object) -> object:
    headers = {**_auth(keys, **auth), "Idempotency-Key": f"idem-{uuid4().hex}"}  # type: ignore[arg-type]
    return client.post(path, headers=headers, json=body)


def test_synthetic_alert_creates_one_enriched_incident(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    suffix = uuid4().hex[:10]
    alert = {
        "source": "synthetic_lab",
        "external_id": f"slice-alert-{suffix}",
        "event_class": "alert",
        "severity": "critical",
        "status": "open",
        "summary": f"slice-mem-{suffix}",
        "resource": {"identity": SLICE_WORKLOAD_EXTERNAL_ID},
    }
    created = _post(api_client, rsa_keys, "/api/v1/events", alert)
    assert created.status_code == 201, created.text
    event = created.json()
    assert event["correlation_group_id"]
    assert event["suppressed"] is False

    group = api_client.get(
        f"/api/v1/events/groups/{event['correlation_group_id']}",
        headers=_auth(rsa_keys),
    )
    assert group.status_code == 200, group.text
    incident_id = group.json()["incident_id"]
    assert incident_id

    incident = api_client.get(f"/api/v1/incidents/{incident_id}", headers=_auth(rsa_keys))
    assert incident.status_code == 200, incident.text
    body = incident.json()
    assert body["queued_investigation"] is False
    assert body["state"] == "new"
    assert body["priority"] == "P1"
    assert body["service_id"] == SLICE_BUSINESS_EXTERNAL_ID
    assert body["configuration_item_id"] == SLICE_WORKLOAD_EXTERNAL_ID
    assert body["service_uuid"] == str(SLICE_BUSINESS_ID)
    assert body["configuration_item_uuid"] == str(SLICE_WORKLOAD_ID)
    assert event["id"] in {row["id"] for row in body["related_events"]}

    duplicate = _post(api_client, rsa_keys, "/api/v1/events", alert)
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["id"] == event["id"]

    second = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        {
            **alert,
            "external_id": f"slice-alert-b-{suffix}",
            "summary": f"slice-cpu-{suffix}",
        },
    )
    assert second.status_code == 201, second.text
    assert second.json()["correlation_group_id"] == event["correlation_group_id"]

    refreshed = api_client.get(f"/api/v1/incidents/{incident_id}", headers=_auth(rsa_keys))
    related_ids = {row["id"] for row in refreshed.json()["related_events"]}
    assert event["id"] in related_ids
    assert second.json()["id"] in related_ids

    timers = api_client.get(
        "/api/v1/sla/timers",
        headers=_auth(rsa_keys),
        params={"incident_id": incident_id},
    )
    assert timers.status_code == 200, timers.text
    clocks = timers.json()["data"]
    assert {row["clock_type"] for row in clocks} == {"response", "restore"}
    assert all(row["status"] == "running" for row in clocks)
    assert all(row["policy_revision_id"] == str(SLICE_REVISION_ID) for row in clocks)

    health = api_client.get(
        f"/api/v1/services/{SLICE_BUSINESS_ID}/health",
        headers=_auth(rsa_keys),
    )
    assert health.status_code == 200, health.text
    assert health.json()["status"] == "down"
    assert health.json()["basis"] == "events"
    assert health.json()["open_event_count"] >= 1

    beta_auth = _auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent")
    beta_event = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        alert,
        tenant_id=TENANT_BETA_ID,
        sub="lab-beta-agent",
    )
    assert beta_event.status_code == 201, beta_event.text
    hidden_incident = api_client.get(f"/api/v1/incidents/{incident_id}", headers=beta_auth)
    assert hidden_incident.status_code == 404
    hidden_ci = api_client.get(f"/api/v1/cmdb/items/{SLICE_WORKLOAD_ID}", headers=beta_auth)
    assert hidden_ci.status_code == 404
    hidden_svc = api_client.get(f"/api/v1/cmdb/items/{SLICE_BUSINESS_ID}", headers=beta_auth)
    assert hidden_svc.status_code == 404
    hidden_health = api_client.get(
        f"/api/v1/services/{SLICE_BUSINESS_ID}/health", headers=beta_auth
    )
    assert hidden_health.status_code == 404

    denied = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={"action": "restart"},
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "execution_disabled"
