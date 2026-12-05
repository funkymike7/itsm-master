"""Hybrid knowledge search: tenant isolation, exact error, expiry, drafts."""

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

from itsm_api.lab import (
    KB_BETA_ID,
    KB_EXACT_DISPLAY,
    KB_EXACT_ERROR_CODE,
    KB_EXACT_ID,
    KB_EXPIRED_ID,
    KB_NEIGHBOR_DISPLAY,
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


def test_search_exact_error_outranks_and_hides_beta_and_expired(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys),
        json={
            "query": "memory pressure in cluster",
            "error_codes": [KB_EXACT_ERROR_CODE],
            "tenant_id": str(TENANT_BETA_ID),
            "platform": "linux",
        },
    )
    assert response.status_code == 200, response.text
    hits = response.json()["data"]
    ids = [row["id"] for row in hits]
    assert str(KB_EXACT_ID) in ids
    assert ids[0] == str(KB_EXACT_ID)
    assert hits[0]["display_id"] == KB_EXACT_DISPLAY
    assert hits[0]["score_breakdown"]["exact_error"] == 1.0
    assert str(KB_EXPIRED_ID) not in ids
    assert str(KB_BETA_ID) not in ids
    neighbor = next((row for row in hits if row["display_id"] == KB_NEIGHBOR_DISPLAY), None)
    if neighbor is not None:
        assert neighbor["score"] < hits[0]["score"]
        assert neighbor["score_breakdown"]["semantic"] >= hits[0]["score_breakdown"]["semantic"]

    windows = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys),
        json={"query": "memory pressure in cluster", "platform": "windows"},
    )
    assert windows.status_code == 200
    windows_hits = windows.json()["data"]
    assert windows_hits
    assert all(row["platform"] == "windows" for row in windows_hits)
    assert str(KB_EXACT_ID) not in {row["id"] for row in windows_hits}
    assert str(KB_BETA_ID) not in {row["id"] for row in windows_hits}

    expired = api_client.get(
        f"/api/v1/knowledge/articles/{KB_EXPIRED_ID}",
        headers=_auth(rsa_keys),
    )
    assert expired.status_code == 200
    assert expired.json()["expired"] is True
    assert expired.json()["lifecycle"] == "published"

    beta = api_client.get(
        f"/api/v1/knowledge/articles/{KB_EXACT_ID}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 404
    assert beta.headers["content-type"].startswith("application/problem+json")

    hidden = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
        json={"query": "memory pressure in cluster", "error_codes": [KB_EXACT_ERROR_CODE]},
    )
    assert hidden.status_code == 200
    beta_ids = {row["id"] for row in hidden.json()["data"]}
    assert str(KB_EXACT_ID) not in beta_ids
    assert str(KB_BETA_ID) in beta_ids


def test_create_draft_is_not_searchable_and_writes_audit(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    title = f"Draft only {uuid4().hex[:8]}"
    headers = {**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"}
    created = api_client.post(
        "/api/v1/knowledge/articles",
        headers=headers,
        json={
            "title": title,
            "symptoms": "unpublished",
            "error_codes": [KB_EXACT_ERROR_CODE],
            "tenant_id": str(TENANT_BETA_ID),
            "lifecycle": "published",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["lifecycle"] == "draft"
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["display_id"].startswith("KB-")
    article_id = body["id"]

    replay = api_client.post(
        "/api/v1/knowledge/articles",
        headers=headers,
        json={"title": title},
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == article_id

    searched = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys),
        json={"query": title, "error_codes": [KB_EXACT_ERROR_CODE]},
    )
    assert searched.status_code == 200
    assert article_id not in {row["id"] for row in searched.json()["data"]}

    missing = api_client.post(
        "/knowledge/articles",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={"symptoms": "no title"},
    )
    assert missing.status_code == 400
    assert missing.json()["code"] == "invalid_request"

    executions = api_client.post(
        "/api/v1/executions",
        headers=_auth(rsa_keys),
        json={"capability": "reboot", "target_id": "ci-lab-1", "parameters": {}},
    )
    assert executions.status_code == 400
    assert executions.json()["code"] == "missing_idempotency_key"

    actions: set[str] = set()
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        events = api_client.get(
            "/api/v1/audit/events", headers=_auth(rsa_keys), params=params
        )
        payload = events.json()
        actions.update(row["action"] for row in payload["data"])
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    assert "knowledge.article_created" in actions

    from tests.conftest import sqlalchemy_to_psycopg

    from itsm_api.tenancy import set_tenant_guc_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        published = conn.execute(
            "SELECT count(*) FROM knowledge.articles WHERE lifecycle = 'published'"
        ).fetchone()
        drafts = conn.execute(
            "SELECT count(*) FROM knowledge.articles WHERE lifecycle = 'draft'"
        ).fetchone()
    assert published is not None and published[0] >= 2
    assert drafts is not None and drafts[0] >= 1
