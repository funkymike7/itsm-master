"""Policy publish, pin, fail-closed evaluate, tenant isolation, no execute."""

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
    POL_LAB_BETA_ID,
    POL_LAB_DISPLAY,
    POL_LAB_ID,
    POL_LAB_KEY,
    TENANT_ALPHA_ID,
    TENANT_BETA_ID,
)
from itsm_api.main import app
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.policy.types import IdentityUnavailableError, load_lab_policy_document
from itsm_api.tenancy import set_tenant_guc_psycopg

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"
SHA = "a" * 64
PARAMS = "b" * 64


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


def _r0_body(**overrides: object) -> dict:
    payload: dict = {
        "artifact_digest": SHA,
        "parameter_digest": PARAMS,
        "target_id": "ci-lab-workload",
        "environment": "lab",
        "risk": "R0",
        "capability": "collect_diagnostics",
    }
    payload.update(overrides)
    return payload


def _custom_document(suffix: str, **overrides: object) -> dict:
    document = load_lab_policy_document()
    document["id"] = f"lab.execution.{suffix}"
    document.update(overrides)
    return document


def test_seeded_lab_policy_allows_r0_and_hides_beta(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get(f"/api/v1/policies/{POL_LAB_ID}", headers=_auth(rsa_keys))
    assert response.status_code == 200
    payload = response.json()
    assert payload["display_id"] == POL_LAB_DISPLAY
    assert payload["policy_key"] == POL_LAB_KEY
    assert payload["lifecycle"] == "published"
    assert payload["revision"] == 1
    assert payload["document"]["allowed_risks"] == ["R0", "R1"]

    beta = api_client.get(f"/api/v1/policies/{POL_LAB_BETA_ID}", headers=_auth(rsa_keys))
    assert beta.status_code == 404
    assert beta.json()["code"] == "not_found"

    other = api_client.get(
        f"/policies/{POL_LAB_ID}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404

    listed = api_client.get("/api/v1/policies", headers=_auth(rsa_keys))
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert str(POL_LAB_ID) in ids
    assert str(POL_LAB_BETA_ID) not in ids

    allowed = api_client.post(
        "/api/v1/policies/evaluate",
        headers=_auth(rsa_keys),
        json={**_r0_body(), "tenant_id": str(TENANT_BETA_ID)},
    )
    assert allowed.status_code == 200
    body = allowed.json()
    assert body["decision"] == "allow"
    assert body["reasons"] == []
    assert body["policy_key"] == POL_LAB_KEY
    assert body["policy_version"] == 1


def test_publish_revision_is_immutable_and_pins_old_version(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    suffix = uuid4().hex[:8]
    document = _custom_document(suffix)
    created = api_client.post(
        "/api/v1/policies",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pol-{suffix}-create"},
        json={
            "policy_key": document["id"],
            "document": document,
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert created.status_code == 201
    policy = created.json()
    assert policy["tenant_id"] == str(TENANT_ALPHA_ID)
    assert policy["revision"] == 1
    policy_id = policy["id"]
    first_digest = policy["digest_sha256"]

    replay = api_client.post(
        "/policies",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pol-{suffix}-create"},
        json={"policy_key": document["id"], "document": document},
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == policy_id

    tightened = _custom_document(suffix, allowed_risks=["R1"])
    revised = api_client.post(
        f"/api/v1/policies/{policy_id}/revisions",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pol-{suffix}-rev"},
        json={"document": tightened},
    )
    assert revised.status_code == 201
    assert revised.json()["revision"] == 2
    assert revised.json()["digest_sha256"] != first_digest
    assert revised.json()["document"]["allowed_risks"] == ["R1"]

    pinned = api_client.post(
        "/api/v1/policies/evaluate",
        headers=_auth(rsa_keys),
        json=_r0_body(policy_id=policy_id, policy_version=1),
    )
    assert pinned.status_code == 200
    assert pinned.json()["decision"] == "allow"
    assert pinned.json()["policy_version"] == 1

    current = api_client.post(
        "/api/v1/policies/evaluate",
        headers=_auth(rsa_keys),
        json=_r0_body(policy_id=policy_id),
    )
    assert current.status_code == 200
    assert current.json()["decision"] == "deny"
    assert current.json()["policy_version"] == 2

    missing_version = api_client.post(
        "/api/v1/policies/evaluate",
        headers=_auth(rsa_keys),
        json=_r0_body(policy_id=policy_id, policy_version=99),
    )
    assert missing_version.status_code == 503
    assert missing_version.json()["code"] == "policy_unavailable"

    executions = api_client.post(
        "/api/v1/executions",
        headers=_auth(rsa_keys),
        json={"policy_id": policy_id, "target_id": "ci-lab-workload"},
    )
    assert executions.status_code == 400
    assert executions.json()["code"] == "missing_idempotency_key"

    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "UPDATE approval.policy_revisions SET digest_sha256 = %s WHERE policy_id = %s",
                ["0" * 64, policy_id],
            )
        conn.rollback()
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        outbox = conn.execute(
            """
            SELECT event_type FROM integration.outbox
            WHERE tenant_id = %s AND event_type = 'policy.published'
            """,
            [TENANT_ALPHA_ID],
        ).fetchall()
        assert {row[0] for row in outbox} == {"policy.published"}


def test_evaluate_denies_r2_and_fails_closed_when_deps_missing(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    denied = api_client.post(
        "/api/v1/policies/evaluate",
        headers=_auth(rsa_keys),
        json=_r0_body(risk="R2"),
    )
    assert denied.status_code == 200
    assert denied.json()["decision"] == "deny"

    missing = api_client.post(
        "/api/v1/policies/evaluate",
        headers=_auth(rsa_keys),
        json=_r0_body(policy_id=str(uuid4())),
    )
    assert missing.status_code == 503
    assert missing.json()["code"] == "policy_unavailable"
    assert missing.headers["content-type"].startswith("application/problem+json")

    def boom(*_args, **_kwargs):
        raise AuditWriteError("audit insert failed")

    monkeypatch.setattr("itsm_api.modules.policy.service.record_event", boom)
    audit_fail = api_client.post(
        "/api/v1/policies/evaluate",
        headers=_auth(rsa_keys),
        json=_r0_body(),
    )
    assert audit_fail.status_code == 503
    assert audit_fail.json()["code"] == "audit_unavailable"
    assert "decision" not in audit_fail.json()
    assert audit_fail.headers["content-type"].startswith("application/problem+json")

    from sqlalchemy import text

    from itsm_api.db import get_engine
    from itsm_api.modules.policy.service import evaluate_policy
    from itsm_api.tenancy import set_tenant_guc

    engine = get_engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        with pytest.raises(IdentityUnavailableError):
            evaluate_policy(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor="   ",
                body=_r0_body(),
                correlation_id=None,
            )
        conn.execute(text("SELECT 1"))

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
    assert "policy.evaluated" in actions
    assert "policy.published" in actions


def test_force_rls_on_policy_tables(migrated_database: None) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_MIGRATOR_URL"])
    with psycopg.connect(url) as conn:
        rows = conn.execute(
            """
            SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE (n.nspname, c.relname) IN (
                ('approval', 'policies'),
                ('approval', 'policy_revisions'),
                ('approval', 'policy_counters'),
                ('approval', 'idempotency_keys')
            )
            ORDER BY 1
            """
        ).fetchall()
    assert len(rows) == 4
    for table_name, enabled, forced in rows:
        assert enabled is True, table_name
        assert forced is True, table_name
