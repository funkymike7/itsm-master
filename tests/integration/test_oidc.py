"""OIDC /me: tenant from token, 401 on missing/forged, body tenant_id ignored."""

from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app

pytestmark = pytest.mark.integration

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"
ALPHA_SUB = "lab-alpha-agent"
ALPHA_EMAIL = "alpha.agent@lab.itsm.local"


@dataclass(frozen=True)
class RsaKeys:
    private_key: object
    jwk: dict
    kid: str = "lab-test-key"


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


@pytest.fixture(scope="module")
def rsa_keys() -> RsaKeys:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "lab-test-key"
    jwk["alg"] = "RS256"
    jwk["use"] = "sig"
    return RsaKeys(private_key=private_key, jwk=jwk)


@pytest.fixture
def oidc_client(monkeypatch: pytest.MonkeyPatch, rsa_keys: RsaKeys) -> TestClient:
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


def mint_token(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = ALPHA_SUB,
    email: str = ALPHA_EMAIL,
    roles: list[str] | None = None,
    audience: str = AUDIENCE,
    issuer: str = ISSUER,
    expired: bool = False,
) -> str:
    now = datetime.now(UTC)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(minutes=5)
    claims = {
        "sub": sub,
        "email": email,
        "tenant_id": str(tenant_id),
        "iss": issuer,
        "aud": audience,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "realm_access": {"roles": roles or ["engineer"]},
    }
    return jwt.encode(
        claims,
        keys.private_key,  # type: ignore[arg-type]
        algorithm="RS256",
        headers={"kid": keys.kid},
    )


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_me_returns_tenant_from_token(oidc_client: TestClient, rsa_keys: RsaKeys) -> None:
    token = mint_token(rsa_keys)
    response = oidc_client.get("/api/v1/me", headers=auth_header(token))
    assert response.status_code == 200
    body = response.json()
    assert body["sub"] == ALPHA_SUB
    assert body["email"] == ALPHA_EMAIL
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert "engineer" in body["roles"]


def test_me_alias_without_api_prefix(oidc_client: TestClient, rsa_keys: RsaKeys) -> None:
    token = mint_token(rsa_keys)
    response = oidc_client.get("/me", headers=auth_header(token))
    assert response.status_code == 200
    assert response.json()["tenant_id"] == str(TENANT_ALPHA_ID)


def test_missing_token_is_401(oidc_client: TestClient) -> None:
    response = oidc_client.get("/api/v1/me")
    assert response.status_code == 401


def test_forged_alg_none_is_401(oidc_client: TestClient) -> None:
    header = _b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    payload = _b64url(
        json.dumps(
            {
                "sub": ALPHA_SUB,
                "tenant_id": str(TENANT_ALPHA_ID),
                "iss": ISSUER,
                "aud": AUDIENCE,
                "exp": int(time.time()) + 300,
            }
        ).encode()
    )
    token = f"{header}.{payload}."
    response = oidc_client.get("/api/v1/me", headers=auth_header(token))
    assert response.status_code == 401


def test_forged_signature_is_401(oidc_client: TestClient) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(
        {
            "sub": ALPHA_SUB,
            "tenant_id": str(TENANT_ALPHA_ID),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "exp": int(time.time()) + 300,
        },
        other,
        algorithm="RS256",
        headers={"kid": "lab-test-key"},
    )
    response = oidc_client.get("/api/v1/me", headers=auth_header(token))
    assert response.status_code == 401


def test_wrong_audience_is_401(oidc_client: TestClient, rsa_keys: RsaKeys) -> None:
    token = mint_token(rsa_keys, audience="someone-else")
    response = oidc_client.get("/api/v1/me", headers=auth_header(token))
    assert response.status_code == 401


def test_body_tenant_id_is_ignored(oidc_client: TestClient, rsa_keys: RsaKeys) -> None:
    token = mint_token(rsa_keys, tenant_id=TENANT_ALPHA_ID)
    response = oidc_client.request(
        "GET",
        "/api/v1/me",
        headers=auth_header(token),
        json={"tenant_id": str(TENANT_BETA_ID)},
    )
    assert response.status_code == 200
    assert response.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    assert response.json()["tenant_id"] != str(TENANT_BETA_ID)


def test_query_tenant_id_is_ignored(oidc_client: TestClient, rsa_keys: RsaKeys) -> None:
    token = mint_token(rsa_keys, tenant_id=TENANT_ALPHA_ID)
    response = oidc_client.get(
        "/api/v1/me",
        headers=auth_header(token),
        params={"tenant_id": str(TENANT_BETA_ID)},
    )
    assert response.status_code == 200
    assert response.json()["tenant_id"] == str(TENANT_ALPHA_ID)


@pytest.mark.skipif(os.environ.get("ITSM_LIVE_OIDC") != "1", reason="set ITSM_LIVE_OIDC=1")
def test_live_keycloak_password_grant_me() -> None:
    password = os.environ.get("LAB_ALPHA_AGENT_PASSWORD", "")
    assert password, "LAB_ALPHA_AGENT_PASSWORD is required for live OIDC"
    token_response = httpx.post(
        "http://127.0.0.1:8080/realms/itsm/protocol/openid-connect/token",
        data={
            "grant_type": "password",
            "client_id": "itsm-web",
            "username": "alpha.agent",
            "password": password,
        },
        timeout=10.0,
    )
    assert token_response.status_code == 200, token_response.text
    access_token = token_response.json()["access_token"]
    me = httpx.get(
        "http://127.0.0.1:8000/api/v1/me",
        headers=auth_header(access_token),
        timeout=10.0,
    )
    assert me.status_code == 200, me.text
    body = me.json()
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["email"] == ALPHA_EMAIL
