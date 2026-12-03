"""Change API: types, authorization, tenant isolation, audit, linked incidents."""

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

NORMAL_BODY = {
    "summary": "Reduce Prometheus scrape cardinality",
    "change_type": "normal",
    "risk": "medium",
    "impact": "high",
    "urgency": "critical",
    "service_id": "svc-lab-monitoring",
    "implementation_plan": "Drop unused metrics",
    "test_plan": "Confirm scrape duration",
    "recovery_plan": "Revert scrape config",
}

STANDARD_BODY = {
    "summary": "Restart Prometheus pod (standard model)",
    "change_type": "standard",
    "change_model": "std-k8s-restart",
    "risk": "low",
    "impact": "low",
    "urgency": "high",
}

EMERGENCY_BODY = {
    "summary": "Emergency restart after memory storm",
    "change_type": "emergency",
    "risk": "high",
    "impact": "high",
    "urgency": "critical",
}

INCIDENT_BODY = {
    "summary": "Lab monitoring workload memory pressure",
    "source": "monitoring",
    "impact": "high",
    "urgency": "high",
    "service_id": "svc-lab-monitoring",
}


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


def _create_change(
    client: TestClient,
    keys: RsaKeys,
    body: dict,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    extra: dict | None = None,
) -> object:
    payload = dict(body)
    if extra:
        payload.update(extra)
    headers = {
        **_auth(keys, tenant_id=tenant_id),
        "Idempotency-Key": f"idem-{uuid4().hex}",
    }
    return client.post("/api/v1/changes", headers=headers, json=payload)


def _create_incident(client: TestClient, keys: RsaKeys) -> object:
    headers = {
        **_auth(keys),
        "Idempotency-Key": f"idem-{uuid4().hex}",
    }
    return client.post("/api/v1/incidents", headers=headers, json=INCIDENT_BODY)


def _advance(client: TestClient, keys: RsaKeys, change_id: str, target: str, **extra: object):
    return client.post(
        f"/api/v1/changes/{change_id}/transitions",
        headers=_auth(keys),
        json={"to": target, **extra},
    )


def test_create_list_get_ignores_body_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = _create_change(
        api_client, rsa_keys, NORMAL_BODY, extra={"tenant_id": str(TENANT_BETA_ID)}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["state"] == "draft"
    assert body["change_type"] == "normal"
    assert body["urgency"] == "critical"
    assert body["display_id"].startswith("CHG-")
    assert body["authorization_kind"] is None
    change_id = body["id"]

    listed = api_client.get("/api/v1/changes", headers=_auth(rsa_keys))
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert change_id in ids

    fetched = api_client.get(f"/api/v1/changes/{change_id}", headers=_auth(rsa_keys))
    assert fetched.status_code == 200
    assert fetched.headers.get("etag") == f'"{body["record_version"]}"'


def test_cross_tenant_get_is_404(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create_change(api_client, rsa_keys, NORMAL_BODY)
    other = api_client.get(
        f"/api/v1/changes/{created.json()['id']}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404
    assert other.headers["content-type"].startswith("application/problem+json")


def test_urgency_does_not_bypass_authorization(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create_change(api_client, rsa_keys, EMERGENCY_BODY)
    change_id = created.json()["id"]
    assert _advance(api_client, rsa_keys, change_id, "assessed").status_code == 200
    skipped = _advance(api_client, rsa_keys, change_id, "authorized")
    assert skipped.status_code == 409
    assert skipped.json()["code"] == "invalid_transition"
    implementing = _advance(api_client, rsa_keys, change_id, "implementing")
    assert implementing.status_code == 409


def test_standard_preauthorizes_and_normal_completes(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    standard = _create_change(api_client, rsa_keys, STANDARD_BODY)
    sid = standard.json()["id"]
    assert _advance(api_client, rsa_keys, sid, "assessed").status_code == 200
    authorized = _advance(api_client, rsa_keys, sid, "authorized")
    assert authorized.status_code == 200, authorized.text
    assert authorized.json()["authorization_kind"] == "preauthorized_model"
    assert authorized.json()["authorized_by"] == "lab-alpha-agent"

    normal = _create_change(api_client, rsa_keys, NORMAL_BODY)
    nid = normal.json()["id"]
    for target in (
        "assessed",
        "awaiting_approval",
        "authorized",
        "scheduled",
        "implementing",
        "validating",
        "completed",
    ):
        response = _advance(api_client, rsa_keys, nid, target)
        assert response.status_code == 200, response.text
    assert response.json()["authorization_kind"] == "approved"
    reviewed = _advance(
        api_client,
        rsa_keys,
        nid,
        "reviewed",
        post_implementation_review="cardinality reduced; no regression",
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["state"] == "reviewed"


def test_link_incident_and_audit(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    incident = _create_incident(api_client, rsa_keys)
    assert incident.status_code == 201, incident.text
    created = _create_change(
        api_client, rsa_keys, NORMAL_BODY, extra={"incident_ids": [incident.json()["id"]]}
    )
    assert created.status_code == 201, created.text
    assert created.json()["linked_incidents"][0]["id"] == incident.json()["id"]

    actions: set[str] = set()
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
        actions.update(row["action"] for row in payload["data"])
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    assert "change.created" in actions


def test_list_hides_other_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create_change(api_client, rsa_keys, NORMAL_BODY)
    listed = api_client.get(
        "/api/v1/changes",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert created.json()["id"] not in ids
