"""G8 authorize_execution: SoD, bind, tamper invalidation, no execute."""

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
    KB_EXACT_ID,
    KB_EXPIRED_ID,
    TENANT_ALPHA_ID,
    TENANT_BETA_ID,
)
from itsm_api.main import app
from itsm_api.modules.automation.types import r0_lab_body
from itsm_api.tenancy import set_tenant_guc_psycopg

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"
PARAMS = "b" * 64
AUTHOR = "lab-alpha-agent"
REVIEWER = "lab-alpha-admin"
EXECUTOR = "lab-alpha-executor"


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


def _token(keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID, sub: str = AUTHOR) -> str:
    now = datetime.now(UTC)
    email = {
        AUTHOR: "alpha.agent@lab.itsm.local",
        REVIEWER: "alpha.admin@lab.itsm.local",
        EXECUTOR: "alpha.executor@lab.itsm.local",
    }.get(sub, "alpha.agent@lab.itsm.local")
    if tenant_id == TENANT_BETA_ID:
        email = "beta.agent@lab.itsm.local"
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
    keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID, sub: str = AUTHOR
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _expiry(*, hours: float = 1) -> str:
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


def _draft_body(suffix: str, *, risk: str = "R0") -> dict:
    body = r0_lab_body(documentation=f"G8 draft {suffix} is inert.\n")
    body["package_key"] = f"lab.linux.g8-{suffix}"
    body["version"] = "1.0.0"
    body["risk"] = risk
    return body


def _create_package(client: TestClient, keys: RsaKeys, suffix: str, *, risk: str = "R0") -> dict:
    created = client.post(
        "/api/v1/packages",
        headers={**_auth(keys, sub=AUTHOR), "Idempotency-Key": f"apr-pkg-{suffix}"},
        json=_draft_body(suffix, risk=risk),
    )
    assert created.status_code == 201, created.text
    return created.json()


def _authorize(client: TestClient, keys: RsaKeys, package: dict, **extra: object):
    payload = {
        "action": "authorize_execution",
        "package_id": package["id"],
        "artifact_sha256": package["digest_sha256"],
        "parameter_digest": PARAMS,
        "target_id": "ci-lab-workload",
        "environment": "lab",
        "policy_version": 1,
        "expires_at": _expiry(),
        "tenant_id": str(TENANT_BETA_ID),
    }
    payload.update(extra)
    return client.post(
        "/api/v1/approvals",
        headers={
            **_auth(keys, sub=REVIEWER),
            "Idempotency-Key": f"apr-{uuid4().hex}",
        },
        json=payload,
    )


def test_admin_can_authorize_agent_package_and_author_cannot(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    package = _create_package(api_client, rsa_keys, uuid4().hex[:8])

    docs = api_client.post(
        "/api/v1/approvals",
        headers={**_auth(rsa_keys, sub=REVIEWER), "Idempotency-Key": f"apr-docs-{uuid4().hex}"},
        json={
            "action": "approve_documentation",
            "package_id": package["id"],
            "artifact_sha256": package["digest_sha256"],
            "parameter_digest": PARAMS,
            "target_id": "ci-lab-workload",
            "policy_version": 1,
            "expires_at": _expiry(),
        },
    )
    assert docs.status_code == 400
    assert docs.json()["code"] == "invalid_request"

    self_approve = api_client.post(
        "/api/v1/approvals",
        headers={**_auth(rsa_keys, sub=AUTHOR), "Idempotency-Key": f"apr-self-{uuid4().hex}"},
        json={
            "action": "authorize_execution",
            "package_id": package["id"],
            "artifact_sha256": package["digest_sha256"],
            "parameter_digest": PARAMS,
            "target_id": "ci-lab-workload",
            "policy_version": 1,
            "expires_at": _expiry(),
        },
    )
    assert self_approve.status_code == 403
    assert self_approve.json()["code"] == "self_approval_forbidden"

    granted = _authorize(api_client, rsa_keys, package)
    assert granted.status_code == 201, granted.text
    body = granted.json()
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["action"] == "authorize_execution"
    assert body["status"] == "valid"
    assert body["author_subject"] == AUTHOR
    assert body["reviewer_subject"] == REVIEWER
    assert body["display_id"].startswith("APR-")
    decision_id = body["id"]

    beta = api_client.get(
        f"/api/v1/approvals/{decision_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 404

    listed = api_client.get("/api/v1/approvals", headers=_auth(rsa_keys, sub=REVIEWER))
    ids = {row["id"] for row in listed.json()["data"]}
    assert decision_id in ids

    executions = api_client.post(
        "/api/v1/executions",
        headers=_auth(rsa_keys, sub=EXECUTOR),
        json={"approval_id": decision_id, "target_id": "ci-lab-workload"},
    )
    assert executions.status_code == 400
    assert executions.json()["code"] == "missing_idempotency_key"

    past = api_client.post(
        "/api/v1/approvals",
        headers={**_auth(rsa_keys, sub=REVIEWER), "Idempotency-Key": f"apr-past-{uuid4().hex}"},
        json={
            "action": "authorize_execution",
            "package_id": package["id"],
            "artifact_sha256": package["digest_sha256"],
            "parameter_digest": PARAMS,
            "target_id": "ci-lab-workload",
            "policy_version": 1,
            "expires_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
        },
    )
    assert past.status_code == 400
    assert past.json()["code"] == "approval_expired"

    denied = _authorize(api_client, rsa_keys, package, action="deny")
    assert denied.status_code == 201, denied.text
    assert denied.json()["action"] == "deny"
    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        types = {
            row[0]
            for row in conn.execute(
                """
                SELECT event_type FROM integration.outbox
                WHERE tenant_id = %s AND event_type = 'approval.denied'
                """,
                [TENANT_ALPHA_ID],
            ).fetchall()
        }
        assert "approval.denied" in types


def test_tamper_after_bind_records_invalidation(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    suffix = uuid4().hex[:8]
    package = _create_package(api_client, rsa_keys, suffix)
    granted = _authorize(api_client, rsa_keys, package)
    assert granted.status_code == 201, granted.text
    decision_id = granted.json()["id"]
    first_digest = package["digest_sha256"]

    revised_body = _draft_body(suffix)
    revised_body["version"] = "1.1.0"
    revised_body["files"]["documentation.md"] = f"Tampered G8 draft {suffix}.\n"
    revised = api_client.post(
        f"/api/v1/packages/{package['id']}/revisions",
        headers={**_auth(rsa_keys, sub=AUTHOR), "Idempotency-Key": f"apr-rev-{suffix}"},
        json=revised_body,
    )
    assert revised.status_code == 201, revised.text
    assert revised.json()["digest_sha256"] != first_digest

    checked = api_client.get(
        f"/api/v1/approvals/{decision_id}", headers=_auth(rsa_keys, sub=REVIEWER)
    )
    assert checked.status_code == 200
    payload = checked.json()
    assert payload["status"] == "invalidated"
    assert any(item["reason"] == "artifact_digest_mismatch" for item in payload["invalidations"])

    params = api_client.post(
        f"/api/v1/approvals/{decision_id}/check",
        headers=_auth(rsa_keys, sub=REVIEWER),
        json={"parameter_digest": "c" * 64, "tenant_id": str(TENANT_BETA_ID)},
    )
    assert params.status_code == 200
    assert params.json()["status"] == "invalidated"
    reasons = {item["reason"] for item in params.json()["invalidations"]}
    assert "parameter_digest_mismatch" in reasons

    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "UPDATE approval.decisions SET artifact_sha256 = %s WHERE id = %s",
                ["0" * 64, decision_id],
            )
        conn.rollback()
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        types = {
            row[0]
            for row in conn.execute(
                """
                SELECT event_type FROM integration.outbox
                WHERE tenant_id = %s AND event_type IN (
                    'approval.granted', 'approval.invalidated'
                )
                """,
                [TENANT_ALPHA_ID],
            ).fetchall()
        }
        assert "approval.granted" in types
        assert "approval.invalidated" in types


def test_rejected_solution_expired_article_and_r1_change(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    package = _create_package(api_client, rsa_keys, uuid4().hex[:8])
    solution_id = uuid4()
    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        conn.execute(
            """
            INSERT INTO knowledge.solutions (
                id, tenant_id, display_id, article_id, state, citations,
                uncertainty, missing_evidence, diagnostic_procedure,
                proposed_resolution, created_at, created_by, updated_at,
                updated_by, record_version
            )
            VALUES (
                %s, %s, %s, %s, 'rejected', '[]'::jsonb, 'high', '[]'::jsonb,
                '', '', now(), %s, now(), %s, 1
            )
            """,
            [
                solution_id,
                TENANT_ALPHA_ID,
                f"SOL-G8-{uuid4().hex[:8]}",
                KB_EXACT_ID,
                UUID("a1fa0000-0000-4000-8000-000000000011"),
                UUID("a1fa0000-0000-4000-8000-000000000011"),
            ],
        )
        conn.commit()

    rejected = _authorize(api_client, rsa_keys, package, solution_id=str(solution_id))
    assert rejected.status_code == 403
    assert rejected.json()["code"] == "cannot_authorize_rejected"

    expired = _authorize(api_client, rsa_keys, package, article_id=str(KB_EXPIRED_ID))
    assert expired.status_code == 400
    assert expired.json()["code"] == "invalid_request"

    r1 = _create_package(api_client, rsa_keys, uuid4().hex[:8], risk="R1")
    missing_change = _authorize(api_client, rsa_keys, r1)
    assert missing_change.status_code == 400

    change = api_client.post(
        "/api/v1/changes",
        headers={**_auth(rsa_keys, sub=AUTHOR), "Idempotency-Key": f"chg-{uuid4().hex}"},
        json={
            "summary": "Lab G8 R1 fixture",
            "change_type": "standard",
            "change_model": "std-k8s-restart",
            "risk": "low",
            "impact": "low",
            "urgency": "high",
        },
    )
    assert change.status_code == 201, change.text
    change_id = change.json()["id"]
    assert (
        api_client.post(
            f"/api/v1/changes/{change_id}/transitions",
            headers=_auth(rsa_keys, sub=AUTHOR),
            json={"to": "assessed"},
        ).status_code
        == 200
    )
    authorized = api_client.post(
        f"/api/v1/changes/{change_id}/transitions",
        headers=_auth(rsa_keys, sub=AUTHOR),
        json={"to": "authorized"},
    )
    assert authorized.status_code == 200, authorized.text
    r1_ok = _authorize(api_client, rsa_keys, r1, change_id=change_id)
    assert r1_ok.status_code == 201, r1_ok.text
    assert r1_ok.json()["change_id"] == change_id

    knowledge = api_client.post(
        f"/api/v1/solutions/{solution_id}/reviews",
        headers=_auth(rsa_keys, sub=REVIEWER),
        json={"action": "authorize_execution"},
    )
    assert knowledge.status_code == 400


def test_force_rls_on_decision_tables(migrated_database: None) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_MIGRATOR_URL"])
    with psycopg.connect(url) as conn:
        rows = conn.execute(
            """
            SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE (n.nspname, c.relname) IN (
                ('approval', 'decisions'),
                ('approval', 'invalidations'),
                ('approval', 'decision_counters'),
                ('approval', 'decision_idempotency_keys')
            )
            ORDER BY 1
            """
        ).fetchall()
    assert len(rows) == 4
    for table_name, enabled, forced in rows:
        assert enabled is True, table_name
        assert forced is True, table_name
