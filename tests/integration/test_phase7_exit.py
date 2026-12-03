"""Phase 7 exit: six modules isolate; execute stays lab mock; no ROI."""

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

INCIDENT_BODY = {
    "summary": "Lab monitoring workload memory pressure",
    "source": "monitoring",
    "impact": "high",
    "urgency": "high",
    "service_id": "svc-lab-monitoring",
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


def test_phase7_six_modules_isolate_and_execute_stays_mock(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    alpha = _auth(rsa_keys)
    beta = _auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent")

    incident = api_client.post(
        "/api/v1/incidents",
        headers={**alpha, "Idempotency-Key": f"inc-{uuid4().hex}"},
        json=INCIDENT_BODY,
    )
    assert incident.status_code == 201, incident.text
    incident_id = incident.json()["id"]
    major = api_client.post(
        f"/api/v1/incidents/{incident_id}/major",
        headers={**alpha, "Idempotency-Key": f"maj-{uuid4().hex}"},
        json={"commander": "lab-alpha-agent", "communications_cadence": "30m"},
    )
    assert major.status_code == 201, major.text
    assert api_client.get(f"/api/v1/incidents/{incident_id}/major", headers=beta).status_code == 404

    assets = api_client.get("/api/v1/assets", headers=alpha)
    assert assets.status_code == 200
    assert assets.json()["data"]
    beta_assets = api_client.get("/api/v1/assets", headers=beta)
    assert beta_assets.status_code == 200
    assert beta_assets.json()["data"] == []

    release = api_client.post(
        "/api/v1/releases",
        headers={**alpha, "Idempotency-Key": f"rel-{uuid4().hex}"},
        json={"summary": "Lab tracking only", "environment": "lab"},
    )
    assert release.status_code == 201, release.text
    assert (
        api_client.get(f"/api/v1/releases/{release.json()['id']}", headers=beta).status_code == 404
    )

    offering = api_client.post(
        "/api/v1/catalog/offerings",
        headers={**alpha, "Idempotency-Key": f"off-{uuid4().hex}"},
        json={
            "name": "Lab monitoring onboarding",
            "owner": "platform",
            "sla_target": "3 business days",
            "requires_approval": False,
            "fulfillment_workflow": {"tasks": [{"summary": "Create scrape config"}]},
        },
    )
    assert offering.status_code == 201, offering.text
    offering_id = offering.json()["id"]
    form = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms",
        headers={**alpha, "Idempotency-Key": f"frm-{uuid4().hex}"},
        json={"document": {"type": "object", "properties": {"notes": {"type": "string"}}}},
    )
    assert form.status_code == 201, form.text
    assert (
        api_client.get(
            f"/api/v1/catalog/offerings/{offering_id}/forms",
            headers=beta,
        ).status_code
        == 404
    )

    dash_alpha = api_client.get("/api/v1/dashboards/executive", headers=alpha)
    dash_beta = api_client.get("/api/v1/dashboards/executive", headers=beta)
    assert dash_alpha.status_code == 200
    assert dash_beta.status_code == 200
    assert dash_alpha.json()["metrics"]["asset_in_use_count"] >= 1
    assert dash_beta.json()["metrics"]["asset_in_use_count"] == 0
    assert dash_beta.json()["metrics"]["improvement_open_count"] == 0

    improvement = api_client.post(
        "/api/v1/improvements",
        headers={**alpha, "Idempotency-Key": f"imp-{uuid4().hex}"},
        json={
            "summary": "Tune scrape config",
            "expected_benefit": {"value": 1, "unit": "alerts_avoided_per_week"},
            "incident_id": incident_id,
        },
    )
    assert improvement.status_code == 201, improvement.text
    assert (
        api_client.get(f"/api/v1/improvements/{improvement.json()['id']}", headers=beta).status_code
        == 404
    )
    payload = json.dumps(improvement.json())
    assert "$65" not in payload
    assert "58000" not in payload.replace(",", "")

    live = api_client.post(
        "/api/v1/executions",
        headers={**alpha, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "prod-host-1", "approval_id": str(uuid4())},
    )
    assert live.status_code in {400, 403, 409, 422}
    assert live.status_code != 201
    assert "/api/v1/executions/live" not in api_client.get("/openapi.json").json()["paths"]
