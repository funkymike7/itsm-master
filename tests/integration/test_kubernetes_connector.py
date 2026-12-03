"""Kubernetes mock via the connector registry. No live cluster."""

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
K8S_PRESSURE_ID = "ci-lab-k8s-memory-pressure"

pytestmark = pytest.mark.integration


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
    if tenant_id == TENANT_BETA_ID:
        sub = "lab-beta-agent"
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
    keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID, sub: str = "lab-alpha-agent"
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def test_kubernetes_inventory_diagnostics_and_execute_denied(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    connector = api_client.post(
        "/api/v1/connectors",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"k8s-{uuid4().hex}"},
        json={
            "platform": "kubernetes",
            "mode": "mock",
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert connector.status_code == 201, connector.text
    assert connector.json()["platform"] == "kubernetes"
    assert connector.json()["mode"] == "mock"
    assert connector.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    assert connector.json()["capability_document"]["collect_diagnostics"] is True
    assert connector.json()["capability_document"]["execute_approved_action"] is False

    probe = api_client.post(
        f"/api/v1/connectors/{connector.json()['id']}/test-connection",
        headers=_auth(rsa_keys),
    )
    assert probe.status_code == 200, probe.text
    assert probe.json()["ok"] is True
    assert probe.json()["mutated"] is False

    target = api_client.post(
        "/api/v1/targets",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"k8s-tgt-{uuid4().hex}"},
        json={
            "target_id": K8S_PRESSURE_ID,
            "connector_id": connector.json()["id"],
            "environment": "lab",
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert target.status_code == 201, target.text

    diagnostics = api_client.post(
        f"/api/v1/targets/{target.json()['id']}/diagnostics",
        headers=_auth(rsa_keys),
    )
    assert diagnostics.status_code == 200, diagnostics.text
    body = diagnostics.json()
    assert body["status"] == "degraded"
    assert body["mutated"] is False
    assert body["target_id"] == K8S_PRESSURE_ID
    summaries = " ".join(event["summary"] for event in body["events"])
    assert "core.v1.pods.status" in summaries
    assert "core.v1.events.list" in summaries
    assert "metrics.k8s.io.pods" in summaries
    assert body["memory_bytes"] == 8388608

    unlisted = api_client.post(
        f"/api/v1/connectors/{connector.json()['id']}/diagnostics",
        headers=_auth(rsa_keys),
        json={"target_id": "prod-cluster-1"},
    )
    assert unlisted.status_code == 403
    assert unlisted.json()["code"] == "target_not_allowed"

    beta = api_client.get(
        f"/api/v1/connectors/{connector.json()['id']}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID),
    )
    assert beta.status_code == 404

    live = api_client.post(
        "/api/v1/connectors",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"k8s-live-{uuid4().hex}"},
        json={"platform": "kubernetes", "mode": "live_read"},
    )
    assert live.status_code == 201, live.text
    live_probe = api_client.post(
        f"/api/v1/connectors/{live.json()['id']}/test-connection",
        headers=_auth(rsa_keys),
    )
    assert live_probe.status_code == 422
    assert live_probe.json()["code"] == "capability_unsupported"

    execute = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"k8s-exe-{uuid4().hex}"},
        json={"target_id": K8S_PRESSURE_ID, "approval_id": str(uuid4())},
    )
    assert execute.status_code in {400, 403}
    assert execute.json()["code"] != "ok"

    anonymous = api_client.post(
        "/api/v1/executions", json={"target_id": K8S_PRESSURE_ID}
    )
    assert anonymous.status_code == 401
