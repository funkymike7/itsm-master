"""Major-incident overlay: isolation, record-only comms, PIR, execute unchanged."""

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

CREATE_BODY = {
    "summary": "Lab monitoring workload memory pressure",
    "source": "monitoring",
    "impact": "high",
    "urgency": "high",
    "service_id": "svc-lab-monitoring",
    "configuration_item_id": "ci-lab-workload",
    "comment": "Seen on the lab cluster",
    "automation": {
        "investigate": True,
        "search_knowledge": True,
        "propose_remediation": True,
        "execute_automatically": False,
    },
}

OVERLAY_TABLES = (
    "incident.major_incidents",
    "incident.timeline_events",
    "incident.communications",
    "incident.post_incident_reviews",
    "incident.pir_counters",
    "incident.overlay_idempotency_keys",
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


def _create_incident(client: TestClient, keys: RsaKeys) -> dict:
    headers = {**_auth(keys), "Idempotency-Key": f"inc-{uuid4().hex}"}
    response = client.post("/api/v1/incidents", headers=headers, json=CREATE_BODY)
    assert response.status_code == 201, response.text
    return response.json()


def _declare(
    client: TestClient,
    keys: RsaKeys,
    incident_id: str,
    *,
    key: str | None = None,
    body: dict | None = None,
    path: str | None = None,
) -> object:
    payload = {
        "commander": "lab-alpha-agent",
        "communications_cadence": "30m",
        "tenant_id": str(TENANT_BETA_ID),
    }
    if body:
        payload.update(body)
    headers = {**_auth(keys), "Idempotency-Key": key or f"maj-{uuid4().hex}"}
    url = path or f"/api/v1/incidents/{incident_id}/major"
    return client.post(url, headers=headers, json=payload)


def test_declare_stores_overlay_without_auto_p1_or_state_change(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    incident = _create_incident(api_client, rsa_keys)
    incident_id = incident["id"]
    assert incident["priority"] == "P2"
    assert incident["state"] == "new"

    declared = _declare(
        api_client,
        rsa_keys,
        incident_id,
        body={"commander": "bridge-lead; SET app.tenant_id='beta'"},
        path=f"/incidents/{incident_id}/major",
    )
    assert declared.status_code == 201, declared.text
    overlay = declared.json()
    assert overlay["commander"] == "bridge-lead; SET app.tenant_id='beta'"
    assert overlay["communications_cadence"] == "30m"
    assert overlay["status"] == "active"
    assert overlay["priority"] == "P2"
    assert overlay["state"] == "new"
    assert overlay["display_id"] == incident["display_id"]
    assert overlay["incident_id"] == incident_id

    fetched = api_client.get(f"/api/v1/incidents/{incident_id}/major", headers=_auth(rsa_keys))
    assert fetched.status_code == 200
    assert fetched.json()["priority"] == "P2"
    assert fetched.json()["state"] == "new"

    unchanged = api_client.get(f"/api/v1/incidents/{incident_id}", headers=_auth(rsa_keys))
    assert unchanged.status_code == 200
    assert unchanged.json()["priority"] == "P2"
    assert unchanged.json()["state"] == "new"

    beta = api_client.get(
        f"/api/v1/incidents/{incident_id}/major",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 404
    assert beta.headers["content-type"].startswith("application/problem+json")
    assert beta.json()["code"] == "not_found"

    missing = api_client.get(
        f"/api/v1/incidents/{incident_id}/major",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert missing.status_code == 404


def test_idempotent_declare_and_invalid_cadence(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    incident_id = _create_incident(api_client, rsa_keys)["id"]
    key = f"maj-idem-{uuid4().hex}"
    first = _declare(api_client, rsa_keys, incident_id, key=key)
    assert first.status_code == 201, first.text
    replay = _declare(api_client, rsa_keys, incident_id, key=key)
    assert replay.status_code == 200
    assert replay.json()["incident_id"] == incident_id
    assert replay.json()["communications_cadence"] == "30m"

    conflict = _declare(api_client, rsa_keys, incident_id, key=f"maj-other-{uuid4().hex}")
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "conflict"
    assert conflict.headers["content-type"].startswith("application/problem+json")

    other = _create_incident(api_client, rsa_keys)
    bad = _declare(
        api_client,
        rsa_keys,
        other["id"],
        body={"communications_cadence": "5m"},
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "invalid_request"

    no_key = api_client.post(
        f"/api/v1/incidents/{other['id']}/major",
        headers=_auth(rsa_keys),
        json={"communications_cadence": "15m"},
    )
    assert no_key.status_code == 400


def test_timeline_comms_pir_stand_down_and_execute_unchanged(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    incident = _create_incident(api_client, rsa_keys)
    incident_id = incident["id"]
    declared = _declare(api_client, rsa_keys, incident_id)
    assert declared.status_code == 201, declared.text

    comms = api_client.post(
        f"/api/v1/incidents/{incident_id}/communications",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"comm-{uuid4().hex}"},
        json={
            "channel": "email",
            "audience": "stakeholders",
            "body": "Status: investigating. tenant_id=" + str(TENANT_BETA_ID),
            "delivered": True,
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert comms.status_code == 201, comms.text
    recorded = comms.json()
    assert recorded["delivered"] is False
    assert recorded["channel"] == "email"
    assert recorded["state"] == "new"
    assert recorded["priority"] == "P2"

    timeline = api_client.get(f"/api/v1/incidents/{incident_id}/timeline", headers=_auth(rsa_keys))
    assert timeline.status_code == 200
    kinds = [row["kind"] for row in timeline.json()["data"]]
    assert "declared" in kinds
    assert "update" in kinds

    pir = api_client.post(
        f"/api/v1/incidents/{incident_id}/pir",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pir-{uuid4().hex}"},
        json={
            "summary": "Human-authored review",
            "what_happened": "Lab memory pressure",
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert pir.status_code == 201, pir.text
    assert pir.json()["display_id"].startswith("PIR-")
    assert pir.json()["incident_state"] == "new"
    assert pir.json()["priority"] == "P2"

    listed = api_client.get(f"/api/v1/incidents/{incident_id}/pir", headers=_auth(rsa_keys))
    assert listed.status_code == 200
    assert listed.json()["incident_state"] == "new"
    assert len(listed.json()["data"]) == 1

    after = api_client.get(f"/api/v1/incidents/{incident_id}", headers=_auth(rsa_keys))
    assert after.json()["state"] == "new"
    assert after.json()["priority"] == "P2"

    stood = api_client.post(
        f"/api/v1/incidents/{incident_id}/major/stand-down",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"sd-{uuid4().hex}"},
        json={"reason": "service restored", "tenant_id": str(TENANT_BETA_ID)},
    )
    assert stood.status_code == 200, stood.text
    assert stood.json()["status"] == "stand_down"
    assert stood.json()["state"] == "new"
    assert stood.json()["priority"] == "P2"

    beta_timeline = api_client.get(
        f"/api/v1/incidents/{incident_id}/timeline",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta_timeline.status_code == 404
    assert beta_timeline.json()["code"] == "not_found"

    execute = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "ci-lab-workload", "approval_id": str(uuid4())},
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
    assert execute.json()["code"] != "ok"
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
                    'incident.major_declared',
                    'incident.communication_recorded',
                    'incident.pir_recorded',
                    'incident.major_stand_down'
                )
                """,
                [TENANT_ALPHA_ID],
            ).fetchall()
        }
        delivered = conn.execute(
            """
            SELECT delivered FROM incident.communications
            WHERE tenant_id = %s AND incident_id = %s
            """,
            [TENANT_ALPHA_ID, incident_id],
        ).fetchall()
        assert types == {
            "incident.major_declared",
            "incident.communication_recorded",
            "incident.pir_recorded",
            "incident.major_stand_down",
        }
        assert delivered
        assert all(row[0] is False for row in delivered)

        set_tenant_guc_psycopg(conn, TENANT_BETA_ID)
        leaked = conn.execute("SELECT incident_id FROM incident.major_incidents").fetchall()
        assert leaked == []


def test_comms_and_pir_require_major_overlay(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    incident_id = _create_incident(api_client, rsa_keys)["id"]
    comms = api_client.post(
        f"/api/v1/incidents/{incident_id}/communications",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"comm-{uuid4().hex}"},
        json={"channel": "email", "audience": "ops", "body": "not major"},
    )
    assert comms.status_code == 409
    assert comms.json()["code"] == "conflict"

    pir = api_client.post(
        f"/api/v1/incidents/{incident_id}/pir",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pir-{uuid4().hex}"},
        json={"summary": "too early"},
    )
    assert pir.status_code == 409

    missing = api_client.get(f"/api/v1/incidents/{incident_id}/major", headers=_auth(rsa_keys))
    assert missing.status_code == 404
    assert missing.json()["code"] == "not_found"

    unknown = api_client.get(f"/api/v1/incidents/{uuid4()}/major", headers=_auth(rsa_keys))
    assert unknown.status_code == 404
    assert unknown.headers["content-type"].startswith("application/problem+json")


def test_audit_fail_closed_and_force_rls(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    incident_id = _create_incident(api_client, rsa_keys)["id"]

    def boom(*_args, **_kwargs):
        raise AuditWriteError("audit insert failed")

    monkeypatch.setattr("itsm_api.modules.incidents.major.record_event", boom)
    failed = _declare(api_client, rsa_keys, incident_id)
    assert failed.status_code == 503
    assert failed.json()["code"] == "audit_unavailable"
    assert failed.headers["content-type"].startswith("application/problem+json")

    app_url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(app_url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        leftover = conn.execute(
            """
            SELECT incident_id FROM incident.major_incidents
            WHERE incident_id = %s
            """,
            [incident_id],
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
                ('incident', 'major_incidents'),
                ('incident', 'timeline_events'),
                ('incident', 'communications'),
                ('incident', 'post_incident_reviews'),
                ('incident', 'pir_counters'),
                ('incident', 'overlay_idempotency_keys')
            )
            ORDER BY 1
            """
        ).fetchall()
    assert len(rows) == 6
    for table_name, enabled, forced in rows:
        assert enabled is True, table_name
        assert forced is True, table_name

    app_url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(app_url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(f"TRUNCATE {OVERLAY_TABLES[0]}")
        conn.rollback()
