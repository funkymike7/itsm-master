"""SEC-001: rate limits, HMAC webhook, concurrent If-Match, IDOR 404."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from itsm_api.lab import (
    AST_LAPTOP_ID,
    KB_EXACT_ID,
    PKG_R0_ID,
    POL_LAB_ID,
    SLICE_BUSINESS_ID,
    SLICE_CALENDAR_ID,
    TENANT_ALPHA_ID,
    TENANT_BETA_ID,
)
from itsm_api.main import app
from itsm_api.modules.security.ratelimit import reset_rate_limiter
from itsm_api.modules.security.webhook import signature_hex

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"
HMAC_SECRET = "lab-hmac-secret-not-for-prod"

INCIDENT_BODY = {
    "summary": "Lab monitoring workload memory pressure",
    "source": "monitoring",
    "impact": "high",
    "urgency": "high",
    "service_id": "svc-lab-monitoring",
}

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
    monkeypatch.setenv("ITSM_EVENT_HMAC_SECRET", HMAC_SECRET)
    monkeypatch.setattr("itsm_api.deps.fetch_jwks", lambda: {"keys": [rsa_keys.jwk]})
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


def _event() -> dict[str, object]:
    return {
        "source": "synthetic_lab",
        "external_id": f"alert-{uuid4().hex[:12]}",
        "event_class": "alert",
        "severity": "critical",
        "status": "open",
        "summary": f"Lab ingest {uuid4().hex[:8]}",
        "resource": {"identity": "ci-lab-workload"},
    }


def _webhook_headers(
    body: bytes, *, tenant_id: UUID = TENANT_ALPHA_ID, nonce: str | None = None
) -> dict[str, str]:
    ts = str(int(time.time()))
    nonce_value = nonce or f"nonce-{uuid4().hex[:16]}"
    sig = signature_hex(HMAC_SECRET, ts, nonce_value, str(tenant_id), body)
    return {
        "X-ITSM-Timestamp": ts,
        "X-ITSM-Nonce": nonce_value,
        "X-ITSM-Tenant-Id": str(tenant_id),
        "X-ITSM-Signature": sig,
        "Content-Type": "application/json",
    }


def test_health_not_rate_limited(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    monkeypatch.setenv("ITSM_RATE_LIMIT_GET", "2")
    reset_rate_limiter()
    try:
        for _ in range(8):
            response = api_client.get("/health")
            assert response.status_code == 200, response.text
            assert response.json()["status"] == "ok"
    finally:
        reset_rate_limiter()


def test_rate_limit_post_is_429(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    monkeypatch.setenv("ITSM_RATE_LIMIT_POST", "3")
    reset_rate_limiter()
    sub = f"rate-limit-{uuid4().hex[:8]}"
    try:
        last = None
        for _ in range(4):
            last = api_client.post(
                "/api/v1/incidents",
                headers={**_auth(rsa_keys, sub=sub), "Idempotency-Key": f"idem-{uuid4().hex}"},
                json=INCIDENT_BODY,
            )
        assert last is not None
        assert last.status_code == 429, last.text
        assert last.headers["content-type"].startswith("application/problem+json")
        assert last.json()["code"] == "rate_limited"
        assert last.json()["status"] == 429
        assert "Retry-After" in last.headers
    finally:
        reset_rate_limiter()


def test_jwt_event_ingest_unchanged_without_hmac(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.post(
        "/api/v1/events",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json=_event(),
    )
    assert response.status_code == 201, response.text
    assert response.json()["tenant_id"] == str(TENANT_ALPHA_ID)


def test_webhook_hmac_ingest_replay_and_isolation(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    body = json.dumps(_event()).encode("utf-8")
    headers = _webhook_headers(body)
    created = api_client.post("/api/v1/events/webhook", headers=headers, content=body)
    assert created.status_code == 201, created.text
    assert created.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    event_id = created.json()["id"]

    replay = api_client.post("/api/v1/events/webhook", headers=headers, content=body)
    assert replay.status_code == 200, replay.text
    assert replay.json()["id"] == event_id

    beta = api_client.get(
        f"/api/v1/events/{event_id}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 404
    assert beta.json()["code"] == "not_found"


def test_webhook_bad_signature_and_injection(
    api_client: TestClient,
    migrated_database: None,
) -> None:
    body = json.dumps(_event()).encode("utf-8")
    headers = _webhook_headers(body)
    headers["X-ITSM-Signature"] = "00" * 32
    bad = api_client.post("/api/v1/events/webhook", headers=headers, content=body)
    assert bad.status_code == 401
    assert bad.json()["code"] == "unauthorized"

    injected = _webhook_headers(body, nonce="select1--;xx")
    stored = api_client.post("/api/v1/events/webhook", headers=injected, content=body)
    assert stored.status_code == 201, stored.text
    assert stored.json()["tenant_id"] == str(TENANT_ALPHA_ID)

    swapped = _webhook_headers(body)
    swapped["X-ITSM-Tenant-Id"] = str(TENANT_BETA_ID)
    swapped_resp = api_client.post("/api/v1/events/webhook", headers=swapped, content=body)
    assert swapped_resp.status_code == 401


def test_concurrent_if_match_second_writer_412(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    incident = api_client.post(
        "/api/v1/incidents",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json=INCIDENT_BODY,
    )
    assert incident.status_code == 201, incident.text
    incident_id = incident.json()["id"]
    version = incident.json()["record_version"]
    first = api_client.patch(
        f"/api/v1/incidents/{incident_id}",
        headers={**_auth(rsa_keys), "If-Match": f'"{version}"'},
        json={"summary": "first writer"},
    )
    assert first.status_code == 200, first.text
    second = api_client.patch(
        f"/api/v1/incidents/{incident_id}",
        headers={**_auth(rsa_keys), "If-Match": f'"{version}"'},
        json={"summary": "second writer"},
    )
    assert second.status_code == 412, second.text
    assert second.json()["code"] == "precondition_failed"

    change = api_client.post(
        "/api/v1/changes",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json=CHANGE_BODY,
    )
    assert change.status_code == 201, change.text
    change_id = change.json()["id"]
    change_version = change.json()["record_version"]
    c1 = api_client.patch(
        f"/api/v1/changes/{change_id}",
        headers={**_auth(rsa_keys), "If-Match": f'"{change_version}"'},
        json={"summary": "change first"},
    )
    assert c1.status_code == 200, c1.text
    c2 = api_client.patch(
        f"/api/v1/changes/{change_id}",
        headers={**_auth(rsa_keys), "If-Match": f'"{change_version}"'},
        json={"summary": "change second"},
    )
    assert c2.status_code == 412, c2.text
    assert c2.json()["code"] == "precondition_failed"


def test_idor_get_is_404_not_403(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    created = api_client.post(
        "/api/v1/incidents",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json=INCIDENT_BODY,
    )
    assert created.status_code == 201, created.text
    paths = [
        f"/api/v1/incidents/{created.json()['id']}",
        f"/api/v1/knowledge/articles/{KB_EXACT_ID}",
        f"/api/v1/packages/{PKG_R0_ID}",
        f"/api/v1/policies/{POL_LAB_ID}",
        f"/api/v1/sla/calendars/{SLICE_CALENDAR_ID}",
        f"/api/v1/cmdb/items/{SLICE_BUSINESS_ID}",
        f"/api/v1/assets/{AST_LAPTOP_ID}",
    ]
    beta = _auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent")
    for path in paths:
        response = api_client.get(path, headers=beta)
        assert response.status_code == 404, f"{path} -> {response.status_code} {response.text}"
        assert response.json()["code"] == "not_found"
        assert response.status_code != 403
