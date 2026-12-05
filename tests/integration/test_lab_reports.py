"""Lab /reports: isolation, FORCE RLS, include, ignored tenant_id."""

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
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.errors import load_openapi
from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app
from itsm_api.tenancy import set_tenant_guc_psycopg

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"

REPORT_TABLE = "reporting.lab_daily_metrics"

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


def _auth(
    keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID, sub: str = "lab-alpha-agent"
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _card(payload: dict, key: str) -> dict:
    for card in payload["cards"]:
        if card["key"] == key:
            return card
    raise AssertionError(f"missing card {key}")


def test_lab_reports_isolates_tenants_and_ignores_query_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    alpha = api_client.get(
        "/reports",
        headers=_auth(rsa_keys, sub="lab-alpha-agent"),
        params={"tenant_id": str(TENANT_BETA_ID)},
    )
    assert alpha.status_code == 200, alpha.text
    body = alpha.json()
    assert body["id"] == "lab"
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["source"] == "lab_aggregates"
    assert body["grafana"] is False
    assert body["execute"] is False
    assert _card(body, "open_incidents")["value"] >= 4
    assert _card(body, "open_events")["value"] >= 1
    assert _card(body, "sla_timers")["value"] >= 1
    assert len(body["trend"]["points"]) == 7
    assert body["trend"]["key"] == "open_events"
    assert "open_incidents" in body["denominators"]

    dual = api_client.get("/api/v1/reports", headers=_auth(rsa_keys, sub="lab-alpha-agent"))
    assert dual.status_code == 200
    assert dual.json()["tenant_id"] == str(TENANT_ALPHA_ID)

    beta = api_client.get(
        "/api/v1/reports",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
        params={"tenant_id": str(TENANT_ALPHA_ID)},
    )
    assert beta.status_code == 200, beta.text
    beta_body = beta.json()
    assert beta_body["tenant_id"] == str(TENANT_BETA_ID)
    assert _card(beta_body, "open_incidents")["value"] != _card(body, "open_incidents")["value"]
    assert _card(beta_body, "open_incidents")["value"] < _card(body, "open_incidents")["value"]
    assert _card(beta_body, "oi_assessments")["value"] == 0

    included = api_client.get(
        "/api/v1/dashboards/executive",
        headers=_auth(rsa_keys, sub="lab-alpha-agent"),
        params={"include": "reports", "tenant_id": str(TENANT_BETA_ID)},
    )
    assert included.status_code == 200, included.text
    assert included.json()["id"] == "executive"
    assert included.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    assert included.json()["reports"]["tenant_id"] == str(TENANT_ALPHA_ID)
    assert included.json()["reports"]["cards"]

    plain = api_client.get(
        "/api/v1/dashboards/executive",
        headers=_auth(rsa_keys, sub="lab-alpha-agent"),
    )
    assert plain.status_code == 200
    assert "reports" not in plain.json()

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


def test_lab_daily_metrics_force_rls_and_guc(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    seeded = api_client.get("/api/v1/reports", headers=_auth(rsa_keys, sub="lab-alpha-agent"))
    assert seeded.status_code == 200, seeded.text

    app_url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(app_url) as conn:
        conn.execute("SELECT set_config('app.tenant_id', '', true)")
        hidden = conn.execute(f"SELECT count(*) FROM {REPORT_TABLE}").fetchone()
        assert hidden is not None
        assert int(hidden[0]) == 0

        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        alpha_tenants = {
            row[0] for row in conn.execute(f"SELECT DISTINCT tenant_id FROM {REPORT_TABLE}")
        }
        assert TENANT_ALPHA_ID in alpha_tenants
        assert TENANT_BETA_ID not in alpha_tenants

        set_tenant_guc_psycopg(conn, TENANT_BETA_ID)
        beta_tenants = {
            row[0] for row in conn.execute(f"SELECT DISTINCT tenant_id FROM {REPORT_TABLE}")
        }
        assert TENANT_ALPHA_ID not in beta_tenants

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(f"TRUNCATE {REPORT_TABLE}")
        conn.rollback()

    migrator = sqlalchemy_to_psycopg(os.environ["DATABASE_MIGRATOR_URL"])
    with psycopg.connect(migrator) as conn:
        row = conn.execute(
            """
            SELECT c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'reporting' AND c.relname = 'lab_daily_metrics'
            """
        ).fetchone()
        assert row is not None
        assert row[0] is True
        assert row[1] is True

    paths = load_openapi()["paths"]
    assert "/reports" not in paths
    assert "/api/v1/reports" not in paths
    assert load_openapi()["info"]["version"] == "0.9.0-phase9"
