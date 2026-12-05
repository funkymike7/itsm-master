"""Seeded Tenant Alpha device estate is visible and isolated."""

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
from itsm_api.modules.cmdb.estate import DEVICE_CLASSES
from itsm_api.modules.cmdb.types import CI_CLASSES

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


def _alpha(keys: RsaKeys) -> dict[str, str]:
    return _auth(keys, tenant_id=TENANT_ALPHA_ID, sub="lab-alpha-agent")


def test_alpha_estate_classes_relationships_and_impact(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    listed = api_client.get(
        "/api/v1/cmdb/items",
        headers=_alpha(rsa_keys),
        params={"page[size]": "200"},
    )
    assert listed.status_code == 200, listed.text
    rows = listed.json()["data"]
    by_external = {row["external_id"]: row for row in rows}
    classes = {row["ci_class"] for row in rows}
    for name in DEVICE_CLASSES:
        assert name in classes
        assert name in CI_CLASSES

    api = by_external["lab:linux:container:checkout-api"]
    host = by_external["lab:linux:vm:alpha-lnx-app-01"]
    cluster = by_external["lab:cluster:alpha-k8s"]
    assert api["ci_class"] == "linux_container"
    assert api["attributes"]["platform"] == "linux"
    assert host["ci_class"] == "linux_virtual_machine"
    assert by_external["lab:windows:vm:alpha-win-ad-01"]["ci_class"] == "windows_virtual_machine"
    assert by_external["lab:windows:container:billing-api"]["ci_class"] == "windows_container"
    assert by_external["lab:aws:vm:alpha-ec2-checkout-a"]["ci_class"] == "aws_virtual_machine"
    assert by_external["lab:aws:container:checkout-ecs-api"]["ci_class"] == "aws_container"
    assert by_external["lab:azure:vm:alpha-azvm-app-01"]["ci_class"] == "azure_virtual_machine"
    assert by_external["lab:azure:container:checkout-aks-api"]["ci_class"] == "azure_container"

    filtered = api_client.get(
        "/api/v1/cmdb/items",
        headers=_alpha(rsa_keys),
        params={"ci_class": "azure_container", "page[size]": "200"},
    )
    assert filtered.status_code == 200, filtered.text
    assert filtered.json()["data"]
    assert all(row["ci_class"] == "azure_container" for row in filtered.json()["data"])

    rels = api_client.get(
        "/api/v1/cmdb/relationships",
        headers=_alpha(rsa_keys),
        params={"page[size]": "200"},
    )
    assert rels.status_code == 200, rels.text
    assert any(
        rel["from_item_id"] == api["id"]
        and rel["to_item_id"] == host["id"]
        and rel["rel_type"] == "runs_on"
        for rel in rels.json()["data"]
    )

    impact = api_client.get(
        f"/api/v1/cmdb/items/{cluster['id']}/impact",
        headers=_alpha(rsa_keys),
    )
    assert impact.status_code == 200, impact.text
    names = {node["name"] for node in impact.json()["nodes"]}
    assert "checkout" in names
    assert "checkout-api" in names
    assert "Alpha checkout" in names


def test_beta_does_not_see_the_alpha_estate(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    listed = api_client.get(
        "/api/v1/cmdb/items",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
        params={"page[size]": "200"},
    )
    assert listed.status_code == 200, listed.text
    externals = {row["external_id"] for row in listed.json()["data"]}
    assert "lab:linux:vm:alpha-lnx-app-01" not in externals
    assert "lab:azure:container:checkout-aks-api" not in externals


def test_create_accepts_a_device_class(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = api_client.post(
        "/api/v1/cmdb/items",
        headers={**_alpha(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "name": "scratch-azure-container",
            "ci_class": "azure_container",
            "source": "manual",
            "external_id": f"lab:scratch:{uuid4().hex}",
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["ci_class"] == "azure_container"
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
