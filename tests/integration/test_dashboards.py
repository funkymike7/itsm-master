"""Tenant executive dashboard: isolation, compute-on-read, snapshot audit fail-closed."""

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

DASHBOARD_TABLES = (
    "reporting.dashboard_snapshot_counters",
    "reporting.dashboard_snapshots",
    "reporting.dashboard_idempotency_keys",
)

INCIDENT_BODY = {
    "summary": "Lab monitoring workload memory pressure",
    "source": "monitoring",
    "impact": "high",
    "urgency": "high",
    "service_id": "svc-lab-monitoring",
    "configuration_item_id": "ci-lab-workload",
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


def test_executive_dashboard_isolates_tenants_and_zeros(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    alpha = api_client.get("/dashboards/executive", headers=_auth(rsa_keys, sub="lab-alpha-agent"))
    assert alpha.status_code == 200, alpha.text
    body = alpha.json()
    assert body["id"] == "executive"
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["source"] == "compute_on_read"
    assert body["metrics"]["asset_in_use_count"] >= 1
    alpha_priorities = body["metrics"]["open_incidents_by_priority"]
    assert set(alpha_priorities) == {"P1", "P2", "P3", "P4"}
    alpha_p2 = int(alpha_priorities["P2"])
    assert "open_incidents_by_priority" in body["denominators"]

    beta_before = api_client.get(
        "/api/v1/dashboards/executive",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta_before.status_code == 200, beta_before.text
    beta_before_metrics = beta_before.json()["metrics"]
    assert beta_before.json()["tenant_id"] == str(TENANT_BETA_ID)
    assert beta_before_metrics["asset_in_use_count"] == 0
    beta_priorities_before = beta_before_metrics["open_incidents_by_priority"]

    created = api_client.post(
        "/api/v1/incidents",
        headers={**_auth(rsa_keys, sub="lab-alpha-agent"), "Idempotency-Key": f"inc-{uuid4().hex}"},
        json=INCIDENT_BODY,
    )
    assert created.status_code == 201, created.text
    after = api_client.get(
        "/api/v1/dashboards/executive",
        headers=_auth(rsa_keys, sub="lab-alpha-agent"),
    )
    assert after.status_code == 200
    assert after.json()["metrics"]["open_incidents_by_priority"]["P2"] == alpha_p2 + 1
    assert after.json()["metrics"]["asset_in_use_count"] == body["metrics"]["asset_in_use_count"]

    beta = api_client.get(
        "/api/v1/dashboards/executive",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 200, beta.text
    beta_metrics = beta.json()["metrics"]
    assert beta.json()["tenant_id"] == str(TENANT_BETA_ID)
    assert beta_metrics["asset_in_use_count"] == 0
    assert beta_metrics["open_incidents_by_priority"] == beta_priorities_before
    assert beta_metrics["major_incident_active_count"] == 0
    assert beta_metrics["release_in_progress_count"] == 0
    assert beta_metrics["change_failure_recorded_count"] == 0

    execute = api_client.post(
        "/api/v1/executions",
        headers={
            **_auth(rsa_keys, sub="lab-alpha-agent"),
            "Idempotency-Key": f"exe-{uuid4().hex}",
        },
        json={"target_id": "ci-lab-workload", "approval_id": str(uuid4())},
    )
    assert execute.status_code in {400, 403, 409, 422}
    assert execute.status_code != 201


def test_snapshot_write_audit_fail_closed_and_force_rls(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    headers = _auth(rsa_keys, sub="lab-alpha-agent")
    key = f"snap-idem-{uuid4().hex}"
    first = api_client.post(
        "/api/v1/dashboards/executive/snapshots",
        headers={**headers, "Idempotency-Key": key},
        json={"tenant_id": str(TENANT_BETA_ID)},
    )
    assert first.status_code == 201, first.text
    assert first.json()["source"] == "snapshot"
    assert first.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    assert first.json()["metrics"]["asset_in_use_count"] >= 1
    replay = api_client.post(
        "/api/v1/dashboards/executive/snapshots",
        headers={**headers, "Idempotency-Key": key},
        json={},
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]

    listed = api_client.get("/api/v1/dashboards/executive/snapshots", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"]
    beta_list = api_client.get(
        "/api/v1/dashboards/executive/snapshots",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta_list.status_code == 200
    assert beta_list.json()["data"] == []

    def boom(*_args, **_kwargs):
        raise AuditWriteError("audit insert failed")

    monkeypatch.setattr("itsm_api.modules.dashboards.service.record_event", boom)
    failed = api_client.post(
        "/api/v1/dashboards/executive/snapshots",
        headers={**headers, "Idempotency-Key": f"snap-{uuid4().hex}"},
        json={},
    )
    assert failed.status_code == 503
    assert failed.json()["code"] == "audit_unavailable"
    assert failed.headers["content-type"].startswith("application/problem+json")

    app_url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(app_url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        leftover = conn.execute(
            "SELECT id FROM reporting.dashboard_snapshots WHERE display_id <> %s",
            [first.json()["display_id"]],
        ).fetchall()
        assert leftover == []
        types = {
            row[0]
            for row in conn.execute(
                """
                SELECT event_type FROM integration.outbox
                WHERE tenant_id = %s AND event_type = 'dashboard.snapshot_recorded'
                """,
                [TENANT_ALPHA_ID],
            ).fetchall()
        }
        assert "dashboard.snapshot_recorded" in types

    migrator = sqlalchemy_to_psycopg(os.environ["DATABASE_MIGRATOR_URL"])
    with psycopg.connect(migrator) as conn:
        usage = conn.execute(
            "SELECT has_schema_privilege('itsm_app', 'reporting', 'USAGE')"
        ).fetchone()
        assert usage is not None
        assert usage[0] is True
        rows = conn.execute(
            """
            SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE (n.nspname, c.relname) IN (
                ('reporting', 'dashboard_snapshots'),
                ('reporting', 'dashboard_snapshot_counters'),
                ('reporting', 'dashboard_idempotency_keys')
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
            conn.execute(f"TRUNCATE {DASHBOARD_TABLES[1]}")
        conn.rollback()
