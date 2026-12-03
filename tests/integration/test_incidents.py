"""Incident API: tenant isolation, state machine, audit, ignored body tenant_id."""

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

CREATE_BODY = {
    "summary": "Lab monitoring workload memory pressure",
    "source": "monitoring",
    "impact": "high",
    "urgency": "high",
    "service_id": "svc-lab-monitoring",
    "configuration_item_id": "ci-lab-workload",
    "comment": "Seen on the lab cluster",
    "automation": {
        "investigate": True,
        "search_knowledge": True,
        "propose_remediation": True,
        "execute_automatically": False,
    },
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


def _create(
    client: TestClient,
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    key: str | None = None,
    extra: dict | None = None,
) -> object:
    body = dict(CREATE_BODY)
    if extra:
        body.update(extra)
    headers = {
        **_auth(keys, tenant_id=tenant_id),
        "Idempotency-Key": key or f"idem-{uuid4().hex}",
    }
    return client.post("/api/v1/incidents", headers=headers, json=body)


def test_create_list_get_ignores_body_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = _create(
        api_client,
        rsa_keys,
        extra={"tenant_id": str(TENANT_BETA_ID)},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["state"] == "new"
    assert body["priority"] == "P2"
    assert body["impact"] == "multiple_services"
    assert body["queued_investigation"] is False
    assert body["display_id"].startswith("INC-")
    assert any(item["kind"] == "comment" for item in body["activities"])
    incident_id = body["id"]

    listed = api_client.get(
        "/api/v1/incidents",
        headers=_auth(rsa_keys),
        params={"page[size]": "200"},
    )
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert incident_id in ids

    fetched = api_client.get(f"/api/v1/incidents/{incident_id}", headers=_auth(rsa_keys))
    assert fetched.status_code == 200
    assert fetched.headers.get("etag") == f'"{body["record_version"]}"'


def test_cross_tenant_get_is_404(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create(api_client, rsa_keys)
    incident_id = created.json()["id"]
    other = api_client.get(
        f"/api/v1/incidents/{incident_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404
    assert other.headers["content-type"].startswith("application/problem+json")


def test_invalid_transition_conflict(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create(api_client, rsa_keys)
    incident_id = created.json()["id"]
    response = api_client.post(
        f"/api/v1/incidents/{incident_id}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "closed", "reason": "done"},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"


def test_happy_path_transitions_and_patch(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create(api_client, rsa_keys)
    incident_id = created.json()["id"]
    version = created.json()["record_version"]
    headers = _auth(rsa_keys)
    for target in (
        "classified",
        "assigned",
        "investigating",
        "resolution_proposed",
        "resolution_in_progress",
        "resolved",
        "closed",
    ):
        body = {"to": target}
        if target == "resolved":
            body["reason"] = "restored in lab"
        response = api_client.post(
            f"/api/v1/incidents/{incident_id}/transitions",
            headers=headers,
            json=body,
        )
        assert response.status_code == 200, response.text
        assert response.json()["state"] == target
        version = response.json()["record_version"]

    patched = api_client.patch(
        f"/api/v1/incidents/{incident_id}",
        headers={**headers, "If-Match": f'"{version}"'},
        json={"summary": "Updated summary", "tenant_id": str(TENANT_BETA_ID)},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["summary"] == "Updated summary"
    assert patched.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    assert patched.json()["state"] == "closed"


def test_idempotent_create_replays(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    key = f"idem-{uuid4().hex}"
    first = _create(api_client, rsa_keys, key=key)
    second = _create(api_client, rsa_keys, key=key)
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


def test_create_writes_audit(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create(api_client, rsa_keys)
    assert created.status_code == 201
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
    assert "incident.created" in actions


def test_list_hides_other_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create(api_client, rsa_keys)
    incident_id = created.json()["id"]
    listed = api_client.get(
        "/api/v1/incidents",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert incident_id not in ids


def test_patch_requires_if_match(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create(api_client, rsa_keys)
    incident_id = created.json()["id"]
    response = api_client.patch(
        f"/api/v1/incidents/{incident_id}",
        headers=_auth(rsa_keys),
        json={"summary": "No etag"},
    )
    assert response.status_code == 428
    assert response.json()["code"] == "if_match_required"


def test_stale_if_match_is_412(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create(api_client, rsa_keys)
    incident_id = created.json()["id"]
    response = api_client.patch(
        f"/api/v1/incidents/{incident_id}",
        headers={**_auth(rsa_keys), "If-Match": '"999"'},
        json={"summary": "Stale etag"},
    )
    assert response.status_code == 412
    assert response.json()["code"] == "precondition_failed"
