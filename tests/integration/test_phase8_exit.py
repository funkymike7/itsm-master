"""Phase 8 exit: execute stays R0/R1 lab mock; live inventory ids denied."""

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

from itsm_api.lab import TENANT_ALPHA_ID
from itsm_api.main import app

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"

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
    monkeypatch.setattr("itsm_api.deps.fetch_jwks", lambda: {"keys": [rsa_keys.jwk]})
    return TestClient(app)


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


def test_phase8_execute_stays_lab_mock_and_denies_live_inventory(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    headers = {"Authorization": f"Bearer {_token(rsa_keys)}"}
    served = api_client.get("/openapi.json").json()
    assert served["info"]["version"].endswith("phase9")
    assert "/api/v1/executions/live" not in served["paths"]

    live = api_client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "prod-host-1", "approval_id": str(uuid4())},
    )
    assert live.status_code in {400, 403, 409, 422}
    assert live.status_code != 201

    inventory = api_client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "lab-win-alpha", "approval_id": str(uuid4())},
    )
    assert inventory.status_code != 201
