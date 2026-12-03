"""Problem API: tenant isolation, known errors, linked incidents, audit."""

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

CREATE_BODY = {
    "summary": "Repeated Prometheus memory failures",
    "description": "May be cardinality, retention, or scheduling rather than restoration",
    "service_id": "svc-lab-monitoring",
    "hypotheses": ["cardinality explosion", "retention too long"],
    "evidence": ["recurring OOMKilled on prometheus"],
    "workaround": "Restart the Prometheus pod",
}

INCIDENT_BODY = {
    "summary": "Lab monitoring workload memory pressure",
    "source": "monitoring",
    "impact": "high",
    "urgency": "high",
    "service_id": "svc-lab-monitoring",
}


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


def _create_problem(
    client: TestClient,
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    key: str | None = None,
    extra: dict | None = None,
) -> object:
    body = dict(CREATE_BODY)
    if extra:
        body.update(extra)
    headers = {
        **_auth(keys, tenant_id=tenant_id),
        "Idempotency-Key": key or f"idem-{uuid4().hex}",
    }
    return client.post("/api/v1/problems", headers=headers, json=body)


def _create_incident(
    client: TestClient,
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
) -> object:
    headers = {
        **_auth(keys, tenant_id=tenant_id),
        "Idempotency-Key": f"idem-{uuid4().hex}",
    }
    return client.post("/api/v1/incidents", headers=headers, json=INCIDENT_BODY)


def test_create_list_get_ignores_body_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = _create_problem(
        api_client,
        rsa_keys,
        extra={"tenant_id": str(TENANT_BETA_ID)},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["state"] == "identified"
    assert body["display_id"].startswith("PRB-")
    assert body["hypotheses"] == ["cardinality explosion", "retention too long"]
    assert body["workaround"] == "Restart the Prometheus pod"
    assert body["linked_changes"] == []
    problem_id = body["id"]

    listed = api_client.get("/api/v1/problems", headers=_auth(rsa_keys))
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert problem_id in ids

    fetched = api_client.get(f"/api/v1/problems/{problem_id}", headers=_auth(rsa_keys))
    assert fetched.status_code == 200
    assert fetched.headers.get("etag") == f'"{body["record_version"]}"'


def test_cross_tenant_get_is_404(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create_problem(api_client, rsa_keys)
    problem_id = created.json()["id"]
    other = api_client.get(
        f"/api/v1/problems/{problem_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404
    assert other.headers["content-type"].startswith("application/problem+json")


def test_invalid_transition_and_known_error(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create_problem(api_client, rsa_keys)
    problem_id = created.json()["id"]
    headers = _auth(rsa_keys)
    skipped = api_client.post(
        f"/api/v1/problems/{problem_id}/transitions",
        headers=headers,
        json={"to": "closed"},
    )
    assert skipped.status_code == 409
    assert skipped.json()["code"] == "invalid_transition"

    for target in ("assessing", "investigating"):
        response = api_client.post(
            f"/api/v1/problems/{problem_id}/transitions",
            headers=headers,
            json={"to": target},
        )
        assert response.status_code == 200, response.text

    missing = api_client.post(
        f"/api/v1/problems/{problem_id}/transitions",
        headers=headers,
        json={"to": "known_error"},
    )
    assert missing.status_code == 409

    known = api_client.post(
        f"/api/v1/problems/{problem_id}/transitions",
        headers=headers,
        json={"to": "known_error", "confirmed_cause": "Prometheus cardinality explosion"},
    )
    assert known.status_code == 200, known.text
    assert known.json()["state"] == "known_error"
    assert known.json()["confirmed_cause"] == "Prometheus cardinality explosion"


def test_happy_path_to_closed_and_patch(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create_problem(api_client, rsa_keys)
    problem_id = created.json()["id"]
    headers = _auth(rsa_keys)
    steps = (
        ("assessing", {}),
        ("investigating", {}),
        ("known_error", {"confirmed_cause": "retention too high"}),
        ("corrective_action_planned", {}),
        ("resolved", {}),
        ("closed", {}),
    )
    version = created.json()["record_version"]
    for target, extra in steps:
        body = {"to": target, **extra}
        response = api_client.post(
            f"/api/v1/problems/{problem_id}/transitions",
            headers=headers,
            json=body,
        )
        assert response.status_code == 200, response.text
        assert response.json()["state"] == target
        version = response.json()["record_version"]

    patched = api_client.patch(
        f"/api/v1/problems/{problem_id}",
        headers={**headers, "If-Match": f'"{version}"'},
        json={"workaround": "Reduce scrape cardinality", "tenant_id": str(TENANT_BETA_ID)},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["workaround"] == "Reduce scrape cardinality"
    assert patched.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    assert patched.json()["state"] == "closed"


def test_link_incident_increments_recurrence(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    incident = _create_incident(api_client, rsa_keys)
    assert incident.status_code == 201, incident.text
    incident_id = incident.json()["id"]
    created = _create_problem(api_client, rsa_keys, extra={"incident_ids": [incident_id]})
    assert created.status_code == 201, created.text
    assert created.json()["recurrence_count"] == 1
    assert created.json()["linked_incidents"][0]["id"] == incident_id

    second = _create_incident(api_client, rsa_keys)
    linked = api_client.post(
        f"/api/v1/problems/{created.json()['id']}/incidents",
        headers=_auth(rsa_keys),
        json={"incident_id": second.json()["id"]},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["recurrence_count"] == 2
    assert len(linked.json()["linked_incidents"]) == 2


def test_create_writes_audit(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create_problem(api_client, rsa_keys)
    assert created.status_code == 201
    actions: set[str] = set()
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        events = api_client.get(
            "/api/v1/audit/events", headers=_auth(rsa_keys), params=params
        )
        assert events.status_code == 200
        payload = events.json()
        actions.update(row["action"] for row in payload["data"])
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    assert "problem.created" in actions


def test_list_hides_other_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = _create_problem(api_client, rsa_keys)
    problem_id = created.json()["id"]
    listed = api_client.get(
        "/api/v1/problems",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert problem_id not in ids
