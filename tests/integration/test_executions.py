"""Gated lab mock execute: SoD, bind, tamper, no unmanaged targets."""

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
    TENANT_ALPHA_ID,
    TENANT_BETA_ID,
)
from itsm_api.main import app
from itsm_api.modules.automation.types import r0_lab_body
from itsm_api.modules.execution.runner import reset_lab_fixtures
from itsm_api.tenancy import set_tenant_guc_psycopg

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"
PARAMS = "b" * 64
AUTHOR = "lab-alpha-agent"
REVIEWER = "lab-alpha-admin"
EXECUTOR = "lab-alpha-executor"
R0_TARGET = "ci-lab-workload"
R1_TARGET = "ci-lab-workload-r1"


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
    reset_lab_fixtures()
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
    body = r0_lab_body(documentation=f"EXE draft {suffix} is lab-only.\n")
    body["package_key"] = f"lab.linux.exe-{suffix}"
    body["version"] = "1.0.0"
    body["risk"] = risk
    return body


def _create_package(client: TestClient, keys: RsaKeys, suffix: str, *, risk: str = "R0") -> dict:
    created = client.post(
        "/api/v1/packages",
        headers={**_auth(keys, sub=AUTHOR), "Idempotency-Key": f"exe-pkg-{suffix}"},
        json=_draft_body(suffix, risk=risk),
    )
    assert created.status_code == 201, created.text
    return created.json()


def _authorize(
    client: TestClient,
    keys: RsaKeys,
    package: dict,
    *,
    target_id: str = R0_TARGET,
    **extra: object,
):
    payload = {
        "action": "authorize_execution",
        "package_id": package["id"],
        "artifact_sha256": package["digest_sha256"],
        "parameter_digest": PARAMS,
        "target_id": target_id,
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
            "Idempotency-Key": f"exe-apr-{uuid4().hex}",
        },
        json=payload,
    )


def test_r0_execute_idempotent_and_incident_unchanged(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    package = _create_package(api_client, rsa_keys, uuid4().hex[:8])
    granted = _authorize(api_client, rsa_keys, package)
    assert granted.status_code == 201, granted.text

    incident = api_client.post(
        "/api/v1/incidents",
        headers={**_auth(rsa_keys, sub=AUTHOR), "Idempotency-Key": f"inc-{uuid4().hex}"},
        json={
            "summary": "Lab EXE-001 fixture",
            "impact": "low",
            "urgency": "low",
            "automation": {"execute_automatically": True},
        },
    )
    assert incident.status_code == 201, incident.text
    incident_id = incident.json()["id"]
    before_state = incident.json()["state"]

    key = f"exe-idem-{uuid4().hex}"
    first = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": key},
        json={
            "approval_id": granted.json()["id"],
            "target_id": R0_TARGET,
            "parameter_digest": PARAMS,
            "incident_id": incident_id,
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["state"] == "completed"
    assert body["display_id"].startswith("EXE-")
    assert body["evidence"]["mutated"] is False
    assert body["evidence"]["status"] == "ready"

    replay = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": key},
        json={
            "approval_id": granted.json()["id"],
            "target_id": R0_TARGET,
            "parameter_digest": PARAMS,
        },
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == body["id"]

    fetched = api_client.get(
        f"/api/v1/executions/{body['id']}", headers=_auth(rsa_keys, sub=EXECUTOR)
    )
    assert fetched.status_code == 200
    beta = api_client.get(
        f"/api/v1/executions/{body['id']}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 404

    after = api_client.get(
        f"/api/v1/incidents/{incident_id}", headers=_auth(rsa_keys, sub=AUTHOR)
    )
    assert after.status_code == 200
    assert after.json()["state"] == before_state

    self_exec = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=AUTHOR), "Idempotency-Key": f"exe-self-{uuid4().hex}"},
        json={
            "approval_id": granted.json()["id"],
            "target_id": R0_TARGET,
            "parameter_digest": PARAMS,
        },
    )
    assert self_exec.status_code == 403
    assert self_exec.json()["code"] == "self_execution_forbidden"

    auto = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": f"exe-auto-{uuid4().hex}"},
        json={
            "approval_id": granted.json()["id"],
            "target_id": R0_TARGET,
            "parameter_digest": PARAMS,
            "execute_automatically": True,
        },
    )
    assert auto.status_code == 403
    assert auto.json()["code"] == "execute_automatically_denied"

    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        types = {
            row[0]
            for row in conn.execute(
                """
                SELECT event_type FROM integration.outbox
                WHERE tenant_id = %s AND event_type LIKE 'execution.%%'
                """,
                [TENANT_ALPHA_ID],
            ).fetchall()
        }
        assert "execution.requested" in types
        assert "execution.started" in types
        assert "execution.completed" in types


def test_tamper_mismatch_expired_runner_and_r2(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    suffix = uuid4().hex[:8]
    package = _create_package(api_client, rsa_keys, suffix)
    granted = _authorize(api_client, rsa_keys, package)
    assert granted.status_code == 201, granted.text
    approval_id = granted.json()["id"]

    mismatch_pkg = _create_package(api_client, rsa_keys, uuid4().hex[:8])
    mismatch_apr = _authorize(api_client, rsa_keys, mismatch_pkg)
    assert mismatch_apr.status_code == 201, mismatch_apr.text
    mismatch = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": f"exe-mm-{suffix}"},
        json={
            "approval_id": mismatch_apr.json()["id"],
            "target_id": "prod-host-1",
            "parameter_digest": PARAMS,
        },
    )
    assert mismatch.status_code == 403
    assert mismatch.json()["code"] == "target_mismatch"

    revised_body = _draft_body(suffix)
    revised_body["version"] = "1.1.0"
    revised_body["files"]["documentation.md"] = f"Tampered EXE draft {suffix}.\n"
    revised = api_client.post(
        f"/api/v1/packages/{package['id']}/revisions",
        headers={**_auth(rsa_keys, sub=AUTHOR), "Idempotency-Key": f"exe-rev-{suffix}"},
        json=revised_body,
    )
    assert revised.status_code == 201, revised.text

    tampered = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": f"exe-tamp-{suffix}"},
        json={
            "approval_id": approval_id,
            "target_id": R0_TARGET,
            "parameter_digest": PARAMS,
        },
    )
    assert tampered.status_code == 403
    assert tampered.json()["code"] in {"artifact_digest_mismatch", "approval_invalidated"}

    fresh = _create_package(api_client, rsa_keys, uuid4().hex[:8])
    short = _authorize(api_client, rsa_keys, fresh)
    assert short.status_code == 201, short.text
    future = datetime.now(UTC) + timedelta(hours=2)
    monkeypatch.setattr("itsm_api.modules.execution.service.now_utc", lambda: future)
    expired = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": f"exe-exp-{uuid4().hex}"},
        json={
            "approval_id": short.json()["id"],
            "target_id": R0_TARGET,
            "parameter_digest": PARAMS,
        },
    )
    assert expired.status_code == 403
    assert expired.json()["code"] == "approval_expired"
    from itsm_api.modules.execution.types import now_utc as real_now

    monkeypatch.setattr("itsm_api.modules.execution.service.now_utc", real_now)
    monkeypatch.setattr("itsm_api.modules.execution.service.runner_available", lambda: False)
    blocked_pkg = _create_package(api_client, rsa_keys, uuid4().hex[:8])
    blocked_apr = _authorize(api_client, rsa_keys, blocked_pkg)
    assert blocked_apr.status_code == 201, blocked_apr.text
    unavailable = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": f"exe-run-{uuid4().hex}"},
        json={
            "approval_id": blocked_apr.json()["id"],
            "target_id": R0_TARGET,
            "parameter_digest": PARAMS,
        },
    )
    assert unavailable.status_code == 503
    assert unavailable.json()["code"] == "runner_unavailable"
    monkeypatch.setattr("itsm_api.modules.execution.service.runner_available", lambda: True)

    r2 = _create_package(api_client, rsa_keys, uuid4().hex[:8], risk="R2")
    r2_apr = _authorize(api_client, rsa_keys, r2)
    assert r2_apr.status_code == 201, r2_apr.text
    denied_r2 = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": f"exe-r2-{uuid4().hex}"},
        json={
            "approval_id": r2_apr.json()["id"],
            "target_id": R0_TARGET,
            "parameter_digest": PARAMS,
        },
    )
    assert denied_r2.status_code == 403
    assert denied_r2.json()["code"] in {"risk_denied", "target_not_allowed"}


def test_rejected_solution_and_r1_fixture(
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
                f"SOL-EXE-{uuid4().hex[:8]}",
                KB_EXACT_ID,
                UUID("a1fa0000-0000-4000-8000-000000000011"),
                UUID("a1fa0000-0000-4000-8000-000000000011"),
            ],
        )
        conn.commit()

    granted = _authorize(api_client, rsa_keys, package)
    assert granted.status_code == 201, granted.text
    forged_id = uuid4()
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        src = granted.json()
        conn.execute(
            """
            INSERT INTO approval.decisions (
                id, tenant_id, display_id, action, package_id, revision_id,
                artifact_sha256, parameter_digest, target_id, environment,
                policy_id, policy_version, change_id, solution_id, article_id,
                author_subject, reviewer_subject, reviewer_id, expires_at,
                created_at, created_by, updated_at, updated_by, record_version
            )
            SELECT
                %s, tenant_id, %s, action, package_id, revision_id,
                artifact_sha256, parameter_digest, target_id, environment,
                policy_id, policy_version, change_id, %s, article_id,
                author_subject, reviewer_subject, reviewer_id, expires_at,
                now(), created_by, now(), updated_by, 1
            FROM approval.decisions
            WHERE tenant_id = %s AND id = %s
            """,
            [
                forged_id,
                f"APR-FORGE-{uuid4().hex[:8]}",
                solution_id,
                TENANT_ALPHA_ID,
                src["id"],
            ],
        )
        conn.commit()
    rejected = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": f"exe-rej-{uuid4().hex}"},
        json={
            "approval_id": str(forged_id),
            "target_id": R0_TARGET,
            "parameter_digest": PARAMS,
        },
    )
    assert rejected.status_code == 403
    assert rejected.json()["code"] == "cannot_execute_rejected"

    r1 = _create_package(api_client, rsa_keys, uuid4().hex[:8], risk="R1")
    change = api_client.post(
        "/api/v1/changes",
        headers={**_auth(rsa_keys, sub=AUTHOR), "Idempotency-Key": f"chg-{uuid4().hex}"},
        json={
            "summary": "Lab EXE R1 fixture",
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
    r1_apr = _authorize(
        api_client, rsa_keys, r1, target_id=R1_TARGET, change_id=change_id
    )
    assert r1_apr.status_code == 201, r1_apr.text
    r1_ok = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys, sub=EXECUTOR), "Idempotency-Key": f"exe-r1-{uuid4().hex}"},
        json={
            "approval_id": r1_apr.json()["id"],
            "target_id": R1_TARGET,
            "parameter_digest": PARAMS,
            "capability": "execute_approved_action",
        },
    )
    assert r1_ok.status_code == 201, r1_ok.text
    assert r1_ok.json()["state"] == "completed"
    assert r1_ok.json()["evidence"]["status"] == "healthy"
    assert r1_ok.json()["evidence"]["mutated"] is True


def test_force_rls_on_execution_tables(migrated_database: None) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_MIGRATOR_URL"])
    with psycopg.connect(url) as conn:
        rows = conn.execute(
            """
            SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE (n.nspname, c.relname) IN (
                ('automation', 'executions'),
                ('automation', 'execution_counters'),
                ('automation', 'execution_idempotency_keys')
            )
            ORDER BY 1
            """
        ).fetchall()
    assert len(rows) == 3
    for table_name, enabled, forced in rows:
        assert enabled is True, table_name
        assert forced is True, table_name
