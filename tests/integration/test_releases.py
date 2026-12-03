"""Lab release records: isolation, no live deploy, execute unchanged."""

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

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.tenancy import set_tenant_guc_psycopg

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"

RELEASE_TABLES = (
    "change.release_counters",
    "change.deployment_counters",
    "change.releases",
    "change.deployments",
    "change.release_idempotency_keys",
    "change.deployment_idempotency_keys",
)

CHANGE_BODY = {
    "summary": "Reduce Prometheus scrape cardinality",
    "change_type": "normal",
    "risk": "medium",
    "impact": "high",
    "urgency": "critical",
    "service_id": "svc-lab-monitoring",
    "implementation_plan": "Drop unused metrics",
    "test_plan": "Confirm scrape duration",
    "recovery_plan": "Revert scrape config",
}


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


def _create_change(client: TestClient, keys: RsaKeys) -> dict:
    headers = {**_auth(keys), "Idempotency-Key": f"chg-{uuid4().hex}"}
    response = client.post("/api/v1/changes", headers=headers, json=CHANGE_BODY)
    assert response.status_code == 201, response.text
    return response.json()


def _create_release(
    client: TestClient,
    keys: RsaKeys,
    *,
    extra: dict | None = None,
    key: str | None = None,
    path: str = "/api/v1/releases",
) -> object:
    body = {
        "summary": "Lab scrape cardinality drop; SET app.tenant_id=beta",
        "environment": "lab",
        "tenant_id": str(TENANT_BETA_ID),
        "notes": "record only",
    }
    if extra:
        body.update(extra)
    headers = {**_auth(keys), "Idempotency-Key": key or f"rel-{uuid4().hex}"}
    return client.post(path, headers=headers, json=body)


def test_create_linked_release_beta_404_and_non_lab_denied(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    change = _create_change(api_client, rsa_keys)
    created = _create_release(
        api_client,
        rsa_keys,
        extra={"change_id": change["id"]},
        path="/releases",
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["environment"] == "lab"
    assert body["state"] == "planned"
    assert body["mutated"] is False
    assert body["change_id"] == change["id"]
    assert body["display_id"].startswith("REL-")
    release_id = body["id"]

    fetched = api_client.get(f"/api/v1/releases/{release_id}", headers=_auth(rsa_keys))
    assert fetched.status_code == 200
    assert fetched.json()["summary"] == body["summary"]

    beta = api_client.get(
        f"/api/v1/releases/{release_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 404
    assert beta.headers["content-type"].startswith("application/problem+json")
    assert beta.json()["code"] == "not_found"

    prod = _create_release(api_client, rsa_keys, extra={"environment": "prod"})
    assert prod.status_code == 400
    assert prod.json()["code"] == "invalid_request"

    missing = _create_release(api_client, rsa_keys, extra={"change_id": str(uuid4())})
    assert missing.status_code == 400
    assert missing.json()["code"] == "invalid_request"


def test_record_deployment_mutated_false_and_unmanaged_rejected(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    created = _create_release(api_client, rsa_keys)
    assert created.status_code == 201, created.text
    release_id = created.json()["id"]
    headers = _auth(rsa_keys)

    recorded = api_client.post(
        f"/api/v1/releases/{release_id}/deployments",
        headers={**headers, "Idempotency-Key": f"dep-{uuid4().hex}"},
        json={
            "target_ref": "ci-lab-workload",
            "status": "succeeded",
            "mutated": True,
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert recorded.status_code == 201, recorded.text
    assert recorded.json()["mutated"] is False
    assert recorded.json()["target_ref"] == "ci-lab-workload"
    assert recorded.json()["status"] == "succeeded"

    listed = api_client.get(f"/api/v1/releases/{release_id}/deployments", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"][0]["mutated"] is False

    blocked = api_client.post(
        f"/api/v1/releases/{release_id}/deployments",
        headers={**headers, "Idempotency-Key": f"dep-{uuid4().hex}"},
        json={"target_ref": "https://evil.example/apply"},
    )
    assert blocked.status_code == 400
    assert blocked.json()["code"] == "invalid_request"

    ip_blocked = api_client.post(
        f"/api/v1/releases/{release_id}/deployments",
        headers={**headers, "Idempotency-Key": f"dep-{uuid4().hex}"},
        json={"target_ref": "127.0.0.1"},
    )
    assert ip_blocked.status_code == 400

    for target in ("in_progress", "deployed"):
        response = api_client.post(
            f"/api/v1/releases/{release_id}/transitions",
            headers=headers,
            json={"to": target, "tenant_id": str(TENANT_BETA_ID)},
        )
        assert response.status_code == 200, response.text
        assert response.json()["state"] == target
        assert response.json()["mutated"] is False

    execute = api_client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "ci-lab-workload", "approval_id": str(uuid4())},
    )
    assert execute.status_code in {400, 403, 409, 422}
    assert execute.status_code != 201

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        types = {
            row[0]
            for row in conn.execute(
                """
                SELECT event_type FROM integration.outbox
                WHERE tenant_id = %s AND event_type IN (
                    'release.created', 'release.completed', 'deployment.recorded'
                )
                """,
                [TENANT_ALPHA_ID],
            ).fetchall()
        }
        mutated = conn.execute(
            """
            SELECT mutated FROM change.deployments
            WHERE tenant_id = %s AND release_id = %s
            """,
            [TENANT_ALPHA_ID, release_id],
        ).fetchall()
        assert "release.created" in types
        assert "release.completed" in types
        assert "deployment.recorded" in types
        assert mutated
        assert all(row[0] is False for row in mutated)


def test_idempotent_create_audit_fail_closed_and_force_rls(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    key = f"rel-idem-{uuid4().hex}"
    first = _create_release(api_client, rsa_keys, key=key)
    assert first.status_code == 201, first.text
    replay = _create_release(api_client, rsa_keys, key=key)
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]

    def boom(*_args, **_kwargs):
        raise AuditWriteError("audit insert failed")

    monkeypatch.setattr("itsm_api.modules.releases.service.record_event", boom)
    fail_summary = f"should-not-persist-{uuid4().hex[:8]}"
    failed = _create_release(api_client, rsa_keys, extra={"summary": fail_summary})
    assert failed.status_code == 503
    assert failed.json()["code"] == "audit_unavailable"
    assert failed.headers["content-type"].startswith("application/problem+json")

    app_url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(app_url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        leftover = conn.execute(
            "SELECT id FROM change.releases WHERE summary = %s",
            [fail_summary],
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
                ('change', 'releases'),
                ('change', 'deployments'),
                ('change', 'release_counters'),
                ('change', 'deployment_counters'),
                ('change', 'release_idempotency_keys'),
                ('change', 'deployment_idempotency_keys')
            )
            ORDER BY 1
            """
        ).fetchall()
    assert len(rows) == 6
    for table_name, enabled, forced in rows:
        assert enabled is True, table_name
        assert forced is True, table_name

    with psycopg.connect(app_url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(f"TRUNCATE {RELEASE_TABLES[2]}")
        conn.rollback()
