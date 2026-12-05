"""ITSM-KNW-005: 200 Alpha Kubernetes lab articles; Beta isolated; no execute."""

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

from itsm_api.knowledge_corpus.kubernetes import (
    KUBERNETES_ISSUE_COUNT,
    iter_kubernetes_articles,
    kubernetes_article_id,
    kubernetes_display_id,
)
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
    email = (
        "beta.agent@lab.itsm.local"
        if tenant_id == TENANT_BETA_ID
        else "alpha.agent@lab.itsm.local"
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


def _auth(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _list_all(api_client: TestClient, headers: dict[str, str]) -> list[dict]:
    rows: list[dict] = []
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        response = api_client.get("/api/v1/knowledge/articles", headers=headers, params=params)
        assert response.status_code == 200, response.text
        payload = response.json()
        rows.extend(payload["data"])
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    return rows


def test_alpha_kubernetes_corpus_is_searchable_and_hidden_from_beta(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    first = iter_kubernetes_articles()[0]
    article_id = kubernetes_article_id(1)
    listed = _list_all(api_client, _auth(rsa_keys))
    kubernetes = [row for row in listed if str(row["display_id"]).startswith("KB-K8S-")]
    assert len(kubernetes) == KUBERNETES_ISSUE_COUNT
    assert {row["display_id"] for row in kubernetes} == {
        kubernetes_display_id(index) for index in range(1, KUBERNETES_ISSUE_COUNT + 1)
    }
    assert all(row["platform"] == "kubernetes" for row in kubernetes)
    assert all(row["lifecycle"] == "published" for row in kubernetes)

    got = api_client.get(
        f"/api/v1/knowledge/articles/{article_id}",
        headers=_auth(rsa_keys),
    )
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["display_id"] == "KB-K8S-0001"
    assert body["title"] == first["title"]
    assert body["platform"] == "kubernetes"
    assert "Synthetic lab knowledge" in (body.get("uncertainty") or "")
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)

    searched = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys),
        json={
            "query": first["title"],
            "error_codes": first["error_codes"],
            "platform": "kubernetes",
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert searched.status_code == 200, searched.text
    hits = searched.json()["data"]
    assert hits
    assert hits[0]["display_id"] == "KB-K8S-0001"
    assert hits[0]["platform"] == "kubernetes"
    assert all(row["platform"] == "kubernetes" for row in hits)

    windows = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys),
        json={"query": first["title"], "platform": "windows"},
    )
    assert windows.status_code == 200
    windows_ids = {row["display_id"] for row in windows.json()["data"]}
    assert "KB-K8S-0001" not in windows_ids

    linux = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys),
        json={"query": first["title"], "platform": "linux"},
    )
    assert linux.status_code == 200
    linux_ids = {row["display_id"] for row in linux.json()["data"]}
    assert "KB-K8S-0001" not in linux_ids

    beta = api_client.get(
        f"/api/v1/knowledge/articles/{article_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 404
    assert beta.headers["content-type"].startswith("application/problem+json")

    hidden = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
        json={
            "query": first["title"],
            "error_codes": first["error_codes"],
            "platform": "kubernetes",
        },
    )
    assert hidden.status_code == 200
    beta_ids = {row["display_id"] for row in hidden.json()["data"]}
    assert "KB-K8S-0001" not in beta_ids
    assert not any(str(item).startswith("KB-K8S-") for item in beta_ids)

    executions = api_client.post(
        "/api/v1/executions",
        headers=_auth(rsa_keys),
        json={"capability": "reboot", "target_id": "ci-lab-1", "parameters": {}},
    )
    assert executions.status_code == 400
    assert executions.json()["code"] == "missing_idempotency_key"
