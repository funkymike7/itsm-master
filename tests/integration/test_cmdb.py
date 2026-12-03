"""CMDB items, relationships, isolation, cycles, stale flag, unknown health."""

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


def _post(client: TestClient, keys: RsaKeys, path: str, body: dict) -> object:
    headers = {**_auth(keys), "Idempotency-Key": f"idem-{uuid4().hex}"}
    return client.post(path, headers=headers, json=body)


def _item(name: str, ci_class: str, external_id: str, source: str = "manual") -> dict:
    return {
        "name": name,
        "ci_class": ci_class,
        "source": source,
        "external_id": external_id,
        "environment": "lab",
        "owner": "platform",
        "lifecycle": "in_service",
    }


def test_items_relationships_impact_and_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    service = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/items",
        {
            **_item("lab-monitoring", "business_service", "svc-lab-monitoring"),
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert service.status_code == 201, service.text
    assert service.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    assert service.json()["display_id"].startswith("CI-")
    service_id = service.json()["id"]

    app_svc = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/items",
        _item("lab-prometheus-svc", "application_service", "svc-lab-prometheus"),
    )
    workload = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/items",
        _item("lab-prometheus", "workload", "ns/lab-prometheus"),
    )
    assert app_svc.status_code == 201
    assert workload.status_code == 201
    app_id = app_svc.json()["id"]
    work_id = workload.json()["id"]

    provides = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/relationships",
        {
            "from_item_id": work_id,
            "to_item_id": app_id,
            "rel_type": "provides_service",
        },
    )
    depends = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/relationships",
        {
            "from_item_id": app_id,
            "to_item_id": service_id,
            "rel_type": "depends_on",
        },
    )
    assert provides.status_code == 201, provides.text
    assert depends.status_code == 201, depends.text

    impact = api_client.get(
        f"/api/v1/cmdb/items/{work_id}/impact",
        headers=_auth(rsa_keys),
    )
    assert impact.status_code == 200, impact.text
    body = impact.json()
    assert body["root_id"] == work_id
    assert body["max_depth"] == 8
    ids = {node["id"] for node in body["nodes"]}
    assert work_id in ids
    assert app_id in ids
    paths = [node["path"] for node in body["nodes"] if node["id"] == app_id]
    assert paths and paths[0][0] == work_id

    health = api_client.get(
        f"/api/v1/services/{service_id}/health",
        headers=_auth(rsa_keys),
    )
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["basis"] == "events"

    other = api_client.get(
        f"/api/v1/cmdb/items/{service_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404


def test_duplicate_identity_conflict(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    first = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/items",
        _item("dup-one", "host", "host-dup"),
    )
    second = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/items",
        _item("dup-two", "host", "host-dup"),
    )
    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["code"] == "conflict"


def test_cycle_is_conflict(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    a = _post(api_client, rsa_keys, "/api/v1/cmdb/items", _item("cluster-a", "cluster", "c-a"))
    b = _post(api_client, rsa_keys, "/api/v1/cmdb/items", _item("cluster-b", "cluster", "c-b"))
    assert a.status_code == 201
    first = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/relationships",
        {
            "from_item_id": a.json()["id"],
            "to_item_id": b.json()["id"],
            "rel_type": "contains",
        },
    )
    loop = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/relationships",
        {
            "from_item_id": b.json()["id"],
            "to_item_id": a.json()["id"],
            "rel_type": "contains",
        },
    )
    assert first.status_code == 201
    assert loop.status_code == 409
    assert loop.json()["code"] == "cycle_detected"


def test_connects_to_may_cycle(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    a = _post(api_client, rsa_keys, "/api/v1/cmdb/items", _item("net-a", "network", "net-a"))
    b = _post(api_client, rsa_keys, "/api/v1/cmdb/items", _item("net-b", "network", "net-b"))
    first = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/relationships",
        {
            "from_item_id": a.json()["id"],
            "to_item_id": b.json()["id"],
            "rel_type": "connects_to",
        },
    )
    back = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/relationships",
        {
            "from_item_id": b.json()["id"],
            "to_item_id": a.json()["id"],
            "rel_type": "connects_to",
        },
    )
    assert first.status_code == 201
    assert back.status_code == 201


def test_stale_patch_and_delete_rejected(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _post(
        api_client, rsa_keys, "/api/v1/cmdb/items", _item("stale-host", "host", "host-stale")
    )
    assert created.status_code == 201
    item_id = created.json()["id"]
    version = created.json()["record_version"]
    deleted = api_client.delete(f"/api/v1/cmdb/items/{item_id}", headers=_auth(rsa_keys))
    assert deleted.status_code == 405
    patched = api_client.patch(
        f"/api/v1/cmdb/items/{item_id}",
        headers={**_auth(rsa_keys), "If-Match": f'"{version}"'},
        json={
            "reconciliation_status": "stale",
            "lifecycle": "stale",
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["reconciliation_status"] == "stale"
    assert patched.json()["lifecycle"] == "stale"
    assert patched.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    still = api_client.get(f"/api/v1/cmdb/items/{item_id}", headers=_auth(rsa_keys))
    assert still.status_code == 200


def test_lower_precedence_source_flags_conflict(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/items",
        _item("manual-host", "host", "host-prec", source="manual"),
    )
    assert created.status_code == 201
    version = created.json()["record_version"]
    patched = api_client.patch(
        f"/api/v1/cmdb/items/{created.json()['id']}",
        headers={**_auth(rsa_keys), "If-Match": f'"{version}"'},
        json={"source": "synthetic_lab", "name": "should-not-win"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "manual-host"
    assert patched.json()["source"] == "manual"
    assert patched.json()["reconciliation_status"] == "conflict"


def test_create_writes_audit(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _post(
        api_client, rsa_keys, "/api/v1/cmdb/items", _item("audit-ci", "software", "sw-audit")
    )
    assert created.status_code == 201
    actions: set[str] = set()
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        events = api_client.get("/api/v1/audit/events", headers=_auth(rsa_keys), params=params)
        body = events.json()
        actions.update(row["action"] for row in body["data"])
        cursor = body.get("next_cursor")
        if not cursor:
            break
    assert "cmdb.item_created" in actions


def test_list_hides_other_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _post(
        api_client, rsa_keys, "/api/v1/cmdb/items", _item("alpha-only", "namespace", "ns-alpha")
    )
    listed = api_client.get(
        "/api/v1/cmdb/items",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert created.json()["id"] not in ids
