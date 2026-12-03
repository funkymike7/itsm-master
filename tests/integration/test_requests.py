"""Catalog, request, and work-order API: tenant isolation, entitlement, dependencies."""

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

OFFERING = {
    "name": "Lab monitoring onboarding",
    "owner": "platform",
    "sla_target": "3 business days",
    "requires_approval": False,
    "fulfillment_workflow": {
        "tasks": [
            {"summary": "Create scrape config"},
            {"summary": "Grant dashboard access", "depends_on_index": 0},
        ]
    },
}

SENSITIVE = {
    "name": "Privileged software access",
    "owner": "security",
    "requires_approval": True,
    "requires_entitlement": True,
    "entitlement_key": "lab-privileged-access",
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


def _post(client: TestClient, keys: RsaKeys, path: str, body: dict, **auth: object) -> object:
    headers = {**_auth(keys, **auth), "Idempotency-Key": f"idem-{uuid4().hex}"}  # type: ignore[arg-type]
    return client.post(path, headers=headers, json=body)


def test_offering_request_work_orders_and_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    offering = _post(
        api_client,
        rsa_keys,
        "/api/v1/catalog/offerings",
        {**OFFERING, "tenant_id": str(TENANT_BETA_ID)},
    )
    assert offering.status_code == 201, offering.text
    body = offering.json()
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["display_id"].startswith("OFF-")
    offering_id = body["id"]

    created = _post(
        api_client,
        rsa_keys,
        "/api/v1/requests",
        {
            "offering_id": offering_id,
            "summary": "Onboard lab-prometheus",
            "form_values": {"env": "lab"},
        },
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]
    assert created.json()["state"] == "submitted"
    assert created.json()["display_id"].startswith("REQ-")

    fulfilling = api_client.post(
        f"/api/v1/requests/{request_id}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "fulfilling"},
    )
    assert fulfilling.status_code == 200, fulfilling.text
    wos = fulfilling.json()["work_orders"]
    assert len(wos) == 2
    first, second = wos[0], wos[1]
    assert first["state"] == "queued"
    assert second["depends_on_id"] == first["id"]

    assert (
        api_client.post(
            f"/api/v1/work-orders/{first['id']}/transitions",
            headers=_auth(rsa_keys),
            json={"to": "assigned"},
        ).status_code
        == 200
    )
    started = api_client.post(
        f"/api/v1/work-orders/{first['id']}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "in_progress"},
    )
    assert started.status_code == 200
    blocked = api_client.post(
        f"/api/v1/work-orders/{second['id']}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "assigned"},
    )
    assert blocked.status_code == 200
    too_soon = api_client.post(
        f"/api/v1/work-orders/{second['id']}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "in_progress"},
    )
    assert too_soon.status_code == 409

    assert (
        api_client.post(
            f"/api/v1/work-orders/{first['id']}/transitions",
            headers=_auth(rsa_keys),
            json={"to": "completed"},
        ).status_code
        == 200
    )
    assert (
        api_client.post(
            f"/api/v1/work-orders/{second['id']}/transitions",
            headers=_auth(rsa_keys),
            json={"to": "in_progress"},
        ).status_code
        == 200
    )
    assert (
        api_client.post(
            f"/api/v1/work-orders/{second['id']}/transitions",
            headers=_auth(rsa_keys),
            json={"to": "completed"},
        ).status_code
        == 200
    )
    done = api_client.post(
        f"/api/v1/requests/{request_id}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "fulfilled"},
    )
    assert done.status_code == 200, done.text
    assert done.json()["state"] == "fulfilled"

    other = api_client.get(
        f"/api/v1/requests/{request_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404


def test_sensitive_offering_requires_entitlement(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    offering = _post(api_client, rsa_keys, "/api/v1/catalog/offerings", SENSITIVE)
    assert offering.status_code == 201, offering.text
    created = _post(
        api_client,
        rsa_keys,
        "/api/v1/requests",
        {"offering_id": offering.json()["id"], "summary": "Need root on lab host"},
    )
    assert created.status_code == 201
    request_id = created.json()["id"]
    skipped = api_client.post(
        f"/api/v1/requests/{request_id}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "fulfilling"},
    )
    assert skipped.status_code == 409
    approved = api_client.post(
        f"/api/v1/requests/{request_id}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "awaiting_approval"},
    )
    assert approved.status_code == 200
    denied = api_client.post(
        f"/api/v1/requests/{request_id}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "fulfilling"},
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "entitlement_required"
    ok = api_client.post(
        f"/api/v1/requests/{request_id}/transitions",
        headers=_auth(rsa_keys),
        json={"to": "fulfilling", "entitlement": "lab-privileged-access"},
    )
    assert ok.status_code == 200, ok.text


def test_create_writes_audit(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    offering = _post(api_client, rsa_keys, "/api/v1/catalog/offerings", OFFERING)
    created = _post(
        api_client,
        rsa_keys,
        "/api/v1/requests",
        {"offering_id": offering.json()["id"], "summary": "audit me"},
    )
    assert created.status_code == 201
    actions: set[str] = set()
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        events = api_client.get("/api/v1/audit/events", headers=_auth(rsa_keys), params=params)
        assert events.status_code == 200
        body = events.json()
        actions.update(row["action"] for row in body["data"])
        cursor = body.get("next_cursor")
        if not cursor:
            break
    assert "catalog.offering_created" in actions
    assert "request.created" in actions


def test_patch_etag_and_list_hides_other_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    offering = _post(api_client, rsa_keys, "/api/v1/catalog/offerings", OFFERING)
    created = _post(
        api_client,
        rsa_keys,
        "/api/v1/requests",
        {"offering_id": offering.json()["id"], "summary": "patch me"},
    )
    assert created.status_code == 201
    request_id = created.json()["id"]
    version = created.json()["record_version"]
    missing = api_client.patch(
        f"/api/v1/requests/{request_id}",
        headers=_auth(rsa_keys),
        json={"summary": "no etag"},
    )
    assert missing.status_code == 428
    patched = api_client.patch(
        f"/api/v1/requests/{request_id}",
        headers={**_auth(rsa_keys), "If-Match": f'"{version}"'},
        json={"summary": "Updated summary", "tenant_id": str(TENANT_BETA_ID)},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["summary"] == "Updated summary"
    assert patched.json()["tenant_id"] == str(TENANT_ALPHA_ID)

    listed = api_client.get(
        "/api/v1/requests",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert request_id not in ids


def test_idempotent_create_replays(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    offering = _post(api_client, rsa_keys, "/api/v1/catalog/offerings", OFFERING)
    key = f"idem-{uuid4().hex}"
    body = {"offering_id": offering.json()["id"], "summary": "replay me"}
    headers = {**_auth(rsa_keys), "Idempotency-Key": key}
    first = api_client.post("/api/v1/requests", headers=headers, json=body)
    second = api_client.post("/api/v1/requests", headers=headers, json=body)
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
