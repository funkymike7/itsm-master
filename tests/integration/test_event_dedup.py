"""integration[mock]: duplicate and out-of-order alerts (spec §17)."""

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


def _token(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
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
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _post(
    client: TestClient, keys: RsaKeys, body: dict, *, tenant_id: UUID = TENANT_ALPHA_ID
):
    sub = "lab-beta-agent" if tenant_id == TENANT_BETA_ID else "lab-alpha-agent"
    headers = {
        **_auth(keys, tenant_id=tenant_id, sub=sub),
        "Idempotency-Key": f"idem-{uuid4().hex}",
    }
    return client.post("/api/v1/events", headers=headers, json=body)


def _alert(external_id: str, **overrides: object) -> dict:
    body = {
        "source": "synthetic_lab",
        "external_id": external_id,
        "event_class": "alert",
        "severity": "critical",
        "status": "open",
        "summary": f"Dedup {external_id}",
        "resource": {"identity": "ci-lab-workload"},
        "observed_at": "2026-12-02T18:00:00Z",
    }
    body.update(overrides)
    return body


def test_repeat_fingerprint_updates_count_not_second_row(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    external_id = f"dup-{uuid4().hex[:12]}"
    first = _post(api_client, rsa_keys, _alert(external_id))
    assert first.status_code == 201, first.text
    second = _post(api_client, rsa_keys, _alert(external_id, summary="repeat delivery"))
    assert second.status_code == 200, second.text
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["occurrence_count"] == 2
    assert second.json()["last_seen"] >= first.json()["last_seen"]
    listed = api_client.get(
        "/api/v1/events",
        headers=_auth(rsa_keys),
        params={"page[size]": "200"},
    )
    matches = [
        row for row in listed.json()["data"] if row["external_id"] == external_id
    ]
    assert len(matches) == 1


def test_out_of_order_clear_does_not_create_second_record(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    external_id = f"ooo-{uuid4().hex[:12]}"
    opened = _post(
        api_client,
        rsa_keys,
        _alert(external_id, observed_at="2026-12-02T18:00:00Z"),
    )
    assert opened.status_code == 201
    cleared = _post(
        api_client,
        rsa_keys,
        _alert(
            external_id,
            status="cleared",
            observed_at="2026-12-02T17:59:00Z",
            summary="late clear",
        ),
    )
    assert cleared.status_code == 200
    assert cleared.json()["id"] == opened.json()["id"]
    assert cleared.json()["status"] == "open"
    assert cleared.json()["occurrence_count"] == 2

    applied = _post(
        api_client,
        rsa_keys,
        _alert(
            external_id,
            status="cleared",
            observed_at="2026-12-02T18:05:00Z",
            summary="in-order clear",
        ),
    )
    assert applied.status_code == 200
    assert applied.json()["id"] == opened.json()["id"]
    assert applied.json()["status"] == "cleared"
    assert applied.json()["occurrence_count"] == 3


def test_late_clear_stored_then_applied_when_open_arrives(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    external_id = f"late-{uuid4().hex[:12]}"
    clear_first = _post(
        api_client,
        rsa_keys,
        _alert(
            external_id,
            status="cleared",
            observed_at="2026-12-02T18:10:00Z",
            summary="clear arrived first",
        ),
    )
    assert clear_first.status_code == 201
    assert clear_first.json()["status"] == "cleared"

    older_open = _post(
        api_client,
        rsa_keys,
        _alert(
            external_id,
            status="open",
            observed_at="2026-12-02T18:00:00Z",
            summary="open after stored clear",
        ),
    )
    assert older_open.status_code == 200
    assert older_open.json()["id"] == clear_first.json()["id"]
    assert older_open.json()["status"] == "cleared"
    assert older_open.json()["occurrence_count"] == 2


def test_same_fingerprint_isolated_per_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    external_id = f"iso-{uuid4().hex[:12]}"
    alpha = _post(api_client, rsa_keys, _alert(external_id), tenant_id=TENANT_ALPHA_ID)
    beta = _post(api_client, rsa_keys, _alert(external_id), tenant_id=TENANT_BETA_ID)
    assert alpha.status_code == 201
    assert beta.status_code == 201
    assert alpha.json()["id"] != beta.json()["id"]
    assert alpha.json()["fingerprint"] == beta.json()["fingerprint"]
    assert alpha.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    assert beta.json()["tenant_id"] == str(TENANT_BETA_ID)

    beta_get = api_client.get(
        f"/api/v1/events/{alpha.json()['id']}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta_get.status_code == 404
