"""Tenant Alpha device-estate events drive root cause and impact."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app
from itsm_api.modules.events.estate_signals import RCA_ROOTS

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


def _token(keys: RsaKeys, *, tenant_id: UUID, sub: str) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": sub,
            "email": f"{sub}@lab.itsm.local",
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


def _auth(keys: RsaKeys, *, tenant_id: UUID, sub: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _events(api_client: TestClient, headers: dict[str, str]) -> list[dict]:
    rows: list[dict] = []
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        listed = api_client.get("/api/v1/events", headers=headers, params=params)
        assert listed.status_code == 200, listed.text
        body = listed.json()
        rows.extend(body["data"])
        cursor = body.get("next_cursor")
        if not cursor:
            return rows


def test_each_chain_selects_the_platform_root(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    headers = _auth(keys=rsa_keys, tenant_id=TENANT_ALPHA_ID, sub="lab-alpha-agent")
    by_external = {row["external_id"]: row for row in _events(api_client, headers)}
    for focus_key, root_identity in RCA_ROOTS.items():
        focus = by_external[focus_key]
        detail = api_client.get(
            f"/api/v1/events/{focus['id']}",
            headers=headers,
            params={"include": "rca,impact,itsm"},
        )
        assert detail.status_code == 200, detail.text
        payload = detail.json()
        assessment = payload["root_cause"]["latest"]
        assert assessment["confirmed"] is False
        assert assessment["status"] in {"CANDIDATE", "HYPOTHESIS"}
        selected = next(
            row
            for row in assessment["candidates"]
            if row["event_id"] == assessment["selected_event_id"]
        )
        root = by_external[
            next(key for key, row in by_external.items() if row["id"] == selected["event_id"])
        ]
        assert root["resource"]["identity"] == root_identity
        if focus_key == "est-app":
            assert any(row.get("is_alternative") for row in assessment["candidates"])
        links = payload["itsm_links"]["links"]
        assert any(link["related_type"] == "CI" for link in links)


def test_linux_root_impact_includes_checkout(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    headers = _auth(keys=rsa_keys, tenant_id=TENANT_ALPHA_ID, sub="lab-alpha-agent")
    by_external = {row["external_id"]: row for row in _events(api_client, headers)}
    detail = api_client.get(
        f"/api/v1/events/{by_external['est-lnx-db']['id']}",
        headers=headers,
        params={"include": "impact"},
    )
    assert detail.status_code == 200, detail.text
    impact = detail.json()["impact"]["latest"]
    names = {row["name"] for row in impact["affected_services"]}
    assert "Checkout application" in names or "Alpha checkout" in names
    assert impact["affected_user_count"] is None


def test_beta_does_not_see_alpha_estate_events(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    headers = _auth(keys=rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent")
    externals = {row["external_id"] for row in _events(api_client, headers)}
    assert "est-lnx-db" not in externals
    assert "est-az-aks" not in externals
