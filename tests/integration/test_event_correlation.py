"""Correlation groups, maintenance windows, flapping; no incident creation."""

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
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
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
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _post(client: TestClient, keys: RsaKeys, path: str, body: dict) -> object:
    headers = {**_auth(keys), "Idempotency-Key": f"idem-{uuid4().hex}"}
    return client.post(path, headers=headers, json=body)


def _item(name: str, ci_class: str, external_id: str) -> dict:
    return {
        "name": name,
        "ci_class": ci_class,
        "source": "manual",
        "external_id": external_id,
        "environment": "lab",
        "owner": "platform",
        "lifecycle": "in_service",
    }


def _event(*, identity: str, summary: str, **overrides: object) -> dict:
    body = {
        "source": "synthetic_lab",
        "external_id": f"alert-{uuid4().hex[:12]}",
        "event_class": "alert",
        "severity": "critical",
        "status": "open",
        "summary": summary,
        "resource": {"identity": identity},
        "labels": {},
        "metrics": {},
    }
    body.update(overrides)
    return body


def test_topology_window_flap_sibling_and_no_incident(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    suffix = uuid4().hex[:10]
    app_ext = f"svc-corr-{suffix}"
    work_ext = f"ns/corr-work-{suffix}"
    sibling_ext = f"ns/corr-sib-{suffix}"
    key_a = f"ci-key-a-{suffix}"
    key_b = f"ci-key-b-{suffix}"
    win_ci = f"ci-win-{suffix}"
    flap_ci = f"ci-flap-{suffix}"

    app_ci = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/items",
        _item("corr-app", "application_service", app_ext),
    )
    work_ci = _post(
        api_client, rsa_keys, "/api/v1/cmdb/items", _item("corr-work", "workload", work_ext)
    )
    sib_ci = _post(
        api_client, rsa_keys, "/api/v1/cmdb/items", _item("corr-sib", "workload", sibling_ext)
    )
    assert app_ci.status_code == 201, app_ci.text
    assert work_ci.status_code == 201, work_ci.text
    assert sib_ci.status_code == 201, sib_ci.text

    edge = _post(
        api_client,
        rsa_keys,
        "/api/v1/cmdb/relationships",
        {
            "from_item_id": work_ci.json()["id"],
            "to_item_id": app_ci.json()["id"],
            "rel_type": "provides_service",
        },
    )
    assert edge.status_code == 201, edge.text

    work_evt = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        _event(identity=work_ext, summary=f"corr-work-{suffix}"),
    )
    app_evt = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        _event(identity=app_ext, summary=f"corr-app-{suffix}"),
    )
    sib_evt = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        _event(identity=sibling_ext, summary=f"corr-sib-{suffix}"),
    )
    assert work_evt.status_code == 201, work_evt.text
    assert app_evt.status_code == 201, app_evt.text
    assert sib_evt.status_code == 201, sib_evt.text
    work_group = work_evt.json()["correlation_group_id"]
    app_group = app_evt.json()["correlation_group_id"]
    sib_group = sib_evt.json()["correlation_group_id"]
    assert work_group
    assert work_group == app_group
    assert sib_group
    assert sib_group != work_group
    assert sib_evt.json()["suppressed"] is False
    assert sib_evt.json()["severity"] == "critical"

    group = api_client.get(f"/api/v1/events/groups/{work_group}", headers=_auth(rsa_keys))
    assert group.status_code == 200, group.text
    assert work_evt.json()["id"] in group.json()["member_ids"]
    assert app_evt.json()["id"] in group.json()["member_ids"]
    assert sib_evt.json()["id"] not in group.json()["member_ids"]

    beta_group = api_client.get(
        f"/api/v1/events/groups/{work_group}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta_group.status_code == 404
    assert beta_group.headers["content-type"].startswith("application/problem+json")

    keyed_a = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        _event(
            identity=key_a,
            summary=f"key-a-{suffix}",
            labels={"correlation_key": f"storm-{suffix}"},
        ),
    )
    keyed_b = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        _event(
            identity=key_b,
            summary=f"key-b-{suffix}",
            labels={"correlation_key": f"storm-{suffix}"},
        ),
    )
    assert keyed_a.status_code == 201, keyed_a.text
    assert keyed_b.status_code == 201, keyed_b.text
    assert keyed_a.json()["correlation_group_id"] == keyed_b.json()["correlation_group_id"]
    assert keyed_a.json()["correlation_group_id"] != work_group

    now = datetime.now(UTC)
    window = _post(
        api_client,
        rsa_keys,
        "/api/v1/events/windows",
        {
            "scope_type": "ci",
            "scope_id": win_ci,
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
            "reason": "lab maintenance",
        },
    )
    assert window.status_code == 201, window.text
    assert window.json()["display_id"].startswith("WIN-")
    window_id = window.json()["id"]
    beta_window = api_client.get(
        f"/api/v1/events/windows/{window_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta_window.status_code == 404

    suppressed = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        _event(identity=win_ci, summary=f"maint-{suffix}"),
    )
    assert suppressed.status_code == 201, suppressed.text
    assert suppressed.json()["suppressed"] is True
    assert suppressed.json()["maintenance_window_id"] == window_id
    assert suppressed.json()["correlation_group_id"] is None
    assert "raw" in suppressed.json()
    fetched = api_client.get(
        f"/api/v1/events/{suppressed.json()['id']}", headers=_auth(rsa_keys)
    )
    assert fetched.status_code == 200
    assert fetched.json()["raw"]
    assert fetched.json()["suppressed"] is True

    listed_windows = api_client.get("/events/windows", headers=_auth(rsa_keys))
    assert listed_windows.status_code == 200
    assert window_id in {row["id"] for row in listed_windows.json()["data"]}

    t0 = datetime.now(UTC)
    flap_body = _event(identity=flap_ci, summary=f"flap-{suffix}")
    open_one = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        {**flap_body, "observed_at": t0.isoformat()},
    )
    assert open_one.status_code == 201, open_one.text
    group_id = open_one.json()["correlation_group_id"]
    assert group_id
    event_id = open_one.json()["id"]

    cleared = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        {
            **flap_body,
            "status": "cleared",
            "observed_at": (t0 + timedelta(seconds=2)).isoformat(),
        },
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["id"] == event_id
    assert cleared.json()["correlation_group_id"] == group_id
    cleared_group = api_client.get(f"/api/v1/events/groups/{group_id}", headers=_auth(rsa_keys))
    assert cleared_group.json()["status"] == "cleared"

    reopened = _post(
        api_client,
        rsa_keys,
        "/api/v1/events",
        {
            **flap_body,
            "status": "open",
            "observed_at": (t0 + timedelta(seconds=4)).isoformat(),
        },
    )
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["id"] == event_id
    assert reopened.json()["correlation_group_id"] == group_id
    reopened_group = api_client.get(f"/api/v1/events/groups/{group_id}", headers=_auth(rsa_keys))
    assert reopened_group.json()["status"] == "open"
    assert reopened_group.json()["flap_count"] >= 1

    incidents = api_client.get("/api/v1/incidents", headers=_auth(rsa_keys))
    assert incidents.status_code == 200
    summaries = {row["summary"] for row in incidents.json()["data"]}
    assert f"corr-work-{suffix}" not in summaries
    assert f"corr-sib-{suffix}" not in summaries
    assert f"maint-{suffix}" not in summaries
    assert f"flap-{suffix}" not in summaries

    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        from itsm_api.tenancy import set_tenant_guc_psycopg

        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        types = {
            row[0]
            for row in conn.execute(
                "SELECT event_type FROM integration.outbox "
                "WHERE event_type IN ('event.correlated', 'event.cleared')"
            ).fetchall()
        }
        incident_count = conn.execute("SELECT count(*) FROM incident.incidents").fetchone()
        raw_for_suppressed = conn.execute(
            "SELECT count(*) FROM events.raw r "
            "JOIN events.normalized n ON n.tenant_id = r.tenant_id AND n.raw_id = r.id "
            "WHERE n.id = %s",
            (suppressed.json()["id"],),
        ).fetchone()
    assert "event.correlated" in types
    assert "event.cleared" in types
    assert incident_count is not None
    assert raw_for_suppressed is not None and raw_for_suppressed[0] == 1
