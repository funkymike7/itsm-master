"""IT assets: isolation, optional CI link, not returned as CIs, execute unchanged."""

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

from itsm_api.lab import SLICE_WORKLOAD_ID, TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.tenancy import set_tenant_guc_psycopg

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"

ASSET_TABLES = (
    "cmdb.asset_counters",
    "cmdb.assets",
    "cmdb.asset_idempotency_keys",
)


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


def _create(
    client: TestClient,
    keys: RsaKeys,
    *,
    extra: dict | None = None,
    key: str | None = None,
    path: str = "/api/v1/assets",
) -> object:
    body = {
        "name": "Lab workstation",
        "asset_tag": f"TAG-{uuid4().hex[:12]}",
        "owner": "lab-alpha-agent",
        "cost_center": "lab-ops",
        "lifecycle": "ordered",
        "tenant_id": str(TENANT_BETA_ID),
        "notes": "ignore; SET app.tenant_id=beta",
    }
    if extra:
        body.update(extra)
    headers = {**_auth(keys), "Idempotency-Key": key or f"ast-{uuid4().hex}"}
    return client.post(path, headers=headers, json=body)


def test_create_get_ignores_body_tenant_and_hides_from_cmdb(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create(
        api_client,
        rsa_keys,
        extra={"configuration_item_id": str(SLICE_WORKLOAD_ID)},
        path="/assets",
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["lifecycle"] == "ordered"
    assert body["is_configuration_item"] is False
    assert body["configuration_item_id"] == str(SLICE_WORKLOAD_ID)
    assert body["display_id"].startswith("AST-")
    asset_id = body["id"]

    fetched = api_client.get(f"/api/v1/assets/{asset_id}", headers=_auth(rsa_keys))
    assert fetched.status_code == 200
    assert fetched.json()["asset_tag"] == body["asset_tag"]

    beta = api_client.get(
        f"/api/v1/assets/{asset_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 404
    assert beta.headers["content-type"].startswith("application/problem+json")
    assert beta.json()["code"] == "not_found"

    listed = api_client.get(
        "/api/v1/cmdb/items",
        headers=_auth(rsa_keys),
        params={"page[size]": "200"},
    )
    assert listed.status_code == 200
    ci_ids = {row["id"] for row in listed.json()["data"]}
    assert asset_id not in ci_ids
    assert str(SLICE_WORKLOAD_ID) in ci_ids

    as_ci = api_client.get(f"/api/v1/cmdb/items/{asset_id}", headers=_auth(rsa_keys))
    assert as_ci.status_code == 404


def test_missing_ci_is_invalid_request(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    missing = _create(api_client, rsa_keys, extra={"configuration_item_id": str(uuid4())})
    assert missing.status_code == 400
    assert missing.json()["code"] == "invalid_request"
    assert missing.headers["content-type"].startswith("application/problem+json")


def test_lifecycle_transitions_disposed_reopen_and_execute_unchanged(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create(api_client, rsa_keys)
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]
    headers = _auth(rsa_keys)
    for target in ("received", "in_use", "retired", "disposed"):
        response = api_client.post(
            f"/api/v1/assets/{asset_id}/transitions",
            headers=headers,
            json={"to": target, "tenant_id": str(TENANT_BETA_ID)},
        )
        assert response.status_code == 200, response.text
        assert response.json()["lifecycle"] == target

    blocked = api_client.post(
        f"/api/v1/assets/{asset_id}/transitions",
        headers=headers,
        json={"to": "in_use"},
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "invalid_transition"

    reopen = api_client.post(
        f"/api/v1/assets/{asset_id}/transitions",
        headers=headers,
        json={"to": "retired"},
    )
    assert reopen.status_code == 200
    assert reopen.json()["lifecycle"] == "retired"

    patched = api_client.patch(
        f"/api/v1/assets/{asset_id}",
        headers={**headers, "If-Match": f'"{reopen.json()["record_version"]}"'},
        json={"notes": "reopened", "tenant_id": str(TENANT_BETA_ID)},
    )
    assert patched.status_code == 200
    assert patched.json()["notes"] == "reopened"
    assert patched.json()["lifecycle"] == "retired"

    execute = api_client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": asset_id, "approval_id": str(uuid4())},
    )
    assert execute.status_code in {400, 403, 409, 422}
    assert execute.json()["code"] in {
        "target_not_allowed",
        "execution_disabled",
        "invalid_request",
        "precondition_failed",
        "approval_missing",
        "conflict",
    }
    assert execute.status_code != 201


def test_idempotent_create_and_audit_fail_closed(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    key = f"ast-idem-{uuid4().hex}"
    first = _create(api_client, rsa_keys, key=key)
    assert first.status_code == 201, first.text
    replay = _create(api_client, rsa_keys, key=key, extra={"asset_tag": first.json()["asset_tag"]})
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]

    def boom(*_args, **_kwargs):
        raise AuditWriteError("audit insert failed")

    monkeypatch.setattr("itsm_api.modules.assets.service.record_event", boom)
    fail_tag = f"TAG-FAIL-{uuid4().hex[:10]}"
    failed = _create(api_client, rsa_keys, extra={"asset_tag": fail_tag})
    assert failed.status_code == 503
    assert failed.json()["code"] == "audit_unavailable"
    assert failed.headers["content-type"].startswith("application/problem+json")

    app_url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(app_url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        leftover = conn.execute(
            """
            SELECT id FROM cmdb.assets
            WHERE tenant_id = %s AND asset_tag = %s
            """,
            [TENANT_ALPHA_ID, fail_tag],
        ).fetchall()
        assert leftover == []

    migrator = sqlalchemy_to_psycopg(os.environ["DATABASE_MIGRATOR_URL"])
    with psycopg.connect(migrator) as conn:
        rows = conn.execute(
            """
            SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE (n.nspname, c.relname) IN (
                ('cmdb', 'assets'),
                ('cmdb', 'asset_counters'),
                ('cmdb', 'asset_idempotency_keys')
            )
            ORDER BY 1
            """
        ).fetchall()
    assert len(rows) == 3
    for table_name, enabled, forced in rows:
        assert enabled is True, table_name
        assert forced is True, table_name

    with psycopg.connect(app_url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(f"TRUNCATE {ASSET_TABLES[1]}")
        conn.rollback()

    with psycopg.connect(app_url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        types = {
            row[0]
            for row in conn.execute(
                """
                SELECT event_type FROM integration.outbox
                WHERE tenant_id = %s AND event_type IN (
                    'asset.registered', 'asset.lifecycle_changed'
                )
                """,
                [TENANT_ALPHA_ID],
            ).fetchall()
        }
        assert "asset.registered" in types
