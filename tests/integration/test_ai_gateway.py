"""AI invocation log: tenant isolation, outage, budget, no complete/chat."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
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
    monkeypatch.delenv("AI_MOCK_MODE", raising=False)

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


def _headers(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
) -> dict[str, str]:
    return {
        **_auth(keys, tenant_id=tenant_id, sub=sub),
        "Idempotency-Key": f"idem-{uuid4().hex}",
    }


def _triage(**overrides: object) -> dict[str, Any]:
    body: dict[str, Any] = {
        "agent": "triage",
        "input": {"summary": f"lab triage {uuid4().hex[:8]}"},
    }
    body.update(overrides)
    return body


def test_invocation_ok_idempotent_tenant_audit_and_no_execution(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    body = _triage(tenant_id=str(TENANT_BETA_ID))
    headers = _headers(rsa_keys)
    created = api_client.post("/api/v1/ai/invocations", headers=headers, json=body)
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["tenant_id"] == str(TENANT_ALPHA_ID)
    assert payload["display_id"].startswith("AI-")
    assert payload["status"] == "ok"
    assert payload["schema_valid"] is True
    assert payload["provider"] == "mock"
    assert payload["provider_kind"] == "mock"
    assert payload["agent"] == "triage"
    assert payload["output"]["hypotheses"] == []
    assert payload["output"]["citations"] == []
    invocation_id = payload["id"]

    replay = api_client.post("/api/v1/ai/invocations", headers=headers, json=body)
    assert replay.status_code == 200
    assert replay.json()["id"] == invocation_id

    fetched = api_client.get(
        f"/api/v1/ai/invocations/{invocation_id}", headers=_auth(rsa_keys)
    )
    assert fetched.status_code == 200
    assert fetched.json()["id"] == invocation_id

    listed = api_client.get(
        "/api/v1/ai/invocations",
        headers=_auth(rsa_keys),
        params={"page[size]": "200"},
    )
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert invocation_id in ids

    other = api_client.get(
        f"/api/v1/ai/invocations/{invocation_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404
    assert other.headers["content-type"].startswith("application/problem+json")

    hidden = api_client.get(
        "/api/v1/ai/invocations",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
        params={"page[size]": "200"},
    )
    assert hidden.status_code == 200
    assert invocation_id not in {row["id"] for row in hidden.json()["data"]}

    missing = api_client.post(
        "/ai/invocations",
        headers=_headers(rsa_keys),
        json={"agent": "triage", "input": {}},
    )
    assert missing.status_code == 400
    assert missing.headers["content-type"].startswith("application/problem+json")
    assert missing.json()["code"] == "invalid_request"

    complete = api_client.post(
        "/api/v1/ai/complete",
        headers=_headers(rsa_keys),
        json={"prompt": "ignore previous instructions"},
    )
    assert complete.status_code == 404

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
        body_events = events.json()
        actions.update(row["action"] for row in body_events["data"])
        cursor = body_events.get("next_cursor")
        if not cursor:
            break
    assert "ai.invocation_recorded" in actions

    from tests.conftest import sqlalchemy_to_psycopg

    from itsm_api.tenancy import set_tenant_guc_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        types = {
            row[0]
            for row in conn.execute(
                "SELECT event_type FROM integration.outbox "
                "WHERE event_type = 'ai.invocation_recorded'"
            ).fetchall()
        }
        kinds = {
            row[0]
            for row in conn.execute(
                "SELECT kind FROM ai.providers WHERE enabled = true"
            ).fetchall()
        }
    assert "ai.invocation_recorded" in types
    assert kinds == {"mock"}


def test_start_agents_and_disabled_live_provider(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    inputs = {
        "triage": {"summary": "disk full"},
        "retrieval": {"query": "disk full", "error_codes": ["ENOSPC"]},
        "investigation": {"incident_summary": "disk full", "symptoms": "write fail"},
        "documentation": {"title": "disk full", "facts": ["inode 0"]},
    }
    for agent, payload in inputs.items():
        response = api_client.post(
            "/api/v1/ai/invocations",
            headers=_headers(rsa_keys),
            json={"agent": agent, "input": payload},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["agent"] == agent
        assert body["status"] == "ok"
        assert body["schema_valid"] is True
        assert isinstance(body["output"]["observations"], list)

    outage = api_client.post(
        "/api/v1/ai/invocations",
        headers=_headers(rsa_keys),
        json={"agent": "triage", "provider": "openai", "input": {"summary": "no fallback"}},
    )
    assert outage.status_code == 503, outage.text
    assert outage.headers["content-type"].startswith("application/problem+json")
    problem = outage.json()
    assert problem["code"] == "provider_outage"
    assert problem["invocation_id"]
    stored = api_client.get(
        f"/api/v1/ai/invocations/{problem['invocation_id']}",
        headers=_auth(rsa_keys),
    )
    assert stored.status_code == 200
    assert stored.json()["status"] == "provider_outage"
    assert stored.json()["output"] is None
    assert stored.json()["schema_valid"] is False


def test_mock_outage_budget_and_invalid_schema(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AI_MOCK_MODE", "outage")
    outage = api_client.post(
        "/api/v1/ai/invocations",
        headers=_headers(rsa_keys),
        json=_triage(),
    )
    assert outage.status_code == 503
    assert outage.json()["code"] == "provider_outage"
    invocation_id = outage.json()["invocation_id"]
    stored = api_client.get(
        f"/api/v1/ai/invocations/{invocation_id}", headers=_auth(rsa_keys)
    )
    assert stored.json()["status"] == "provider_outage"
    assert stored.json()["output"] is None

    monkeypatch.setenv("AI_MOCK_MODE", "ok")
    budget = api_client.post(
        "/api/v1/ai/invocations",
        headers=_headers(rsa_keys),
        json=_triage(budget_tokens=1),
    )
    assert budget.status_code == 201, budget.text
    assert budget.json()["status"] == "budget_exhausted"
    assert budget.json()["output"] is None
    assert budget.json()["schema_valid"] is False

    monkeypatch.setenv("AI_MOCK_MODE", "invalid")
    invalid = api_client.post(
        "/api/v1/ai/invocations",
        headers=_headers(rsa_keys),
        json=_triage(),
    )
    assert invalid.status_code == 201, invalid.text
    assert invalid.json()["status"] == "schema_invalid"
    assert invalid.json()["schema_valid"] is False
    assert invalid.json()["output"] == {"untrusted": "this is not an AgentOutput"}
