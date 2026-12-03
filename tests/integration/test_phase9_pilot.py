"""Phase 9 lab/pilot walkthrough. Synthetic tenants. Execute stays mock."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import jwt
import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from itsm_api.lab import (
    KB_BETA_ID,
    KB_EXACT_ERROR_CODE,
    KB_EXACT_ID,
    KB_EXPIRED_ID,
    TENANT_ALPHA_ID,
    TENANT_BETA_ID,
)
from itsm_api.main import app

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"
ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "docs/pilot-gap-catalog.md"
CHARTER = ROOT / "docs/runbooks/pilot.md"
ALLOWED_TAGS = {
    "closed-by-PLT-001",
    "closed-by-FBK-001",
    "closed-by-FIX-001",
    "closed-by-PKG-001",
    "closed-by-OPS-001",
    "fix-in-FIX-001",
    "feedback",
    "deferred-past-phase-9",
}
FROZEN_FIX_IDS = {
    "FIX-PYTEST-DIRTY-DB",
    "FIX-ADR0003-COMPOSE-DRIFT",
    "FIX-COMPOSE-COMMENTS",
    "FIX-SETUP-METRICS-DOC",
}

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
    monkeypatch.setattr("itsm_api.deps.fetch_jwks", lambda: {"keys": [rsa_keys.jwk]})
    return TestClient(app)


def _token(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
) -> str:
    now = datetime.now(UTC)
    email = (
        "beta.agent@lab.itsm.local" if tenant_id == TENANT_BETA_ID else "alpha.agent@lab.itsm.local"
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
    keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID, sub: str = "lab-alpha-agent"
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


@pytest.mark.unit
def test_pilot_charter_and_gap_catalog_exist() -> None:
    charter = CHARTER.read_text(encoding="utf-8")
    assert "synthetic" in charter.lower()
    assert "tenant-alpha" in charter
    assert "tenant-beta" in charter
    assert "R0/R1" in charter
    assert "live hosts" in charter.lower() or "Live hosts" in charter
    assert "lab/pilot" in charter.lower()
    assert "not production" in charter.lower()
    assert "Grafana" in charter
    assert "Helm" in charter
    assert "LLM shell" in charter

    catalog = CATALOG.read_text(encoding="utf-8")
    for frozen in FROZEN_FIX_IDS:
        assert frozen in catalog
    assert "fix-in-FIX-001" in catalog
    for tag in ALLOWED_TAGS:
        assert tag in catalog

    tagged = 0
    for line in catalog.splitlines():
        if not line.startswith("| `"):
            continue
        tagged += 1
        assert any(tag in line for tag in ALLOWED_TAGS), line
    assert tagged >= 12

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert "grafana" not in services
    assert "loki" not in services
    assert "prometheus" not in services
    assert "valkey" not in services
    compose_text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "COMPOSE_PROFILES=obs" not in compose_text
    assert not (ROOT / "infrastructure/helm").exists()
    assert not (ROOT / "infrastructure/kubernetes").exists()
    assert not (ROOT / "infrastructure/terraform").exists()
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "docker compose build api web" in ci
    assert "docker login" not in ci.lower()
    assert "docker push" not in ci.lower()
    assert "docker save" not in ci.lower()
    assert "ghcr.io" not in ci.lower() or "docker login" not in ci.lower()


@pytest.mark.integration
def test_phase9_mocked_closed_loop_walkthrough(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    alpha = _auth(rsa_keys)
    beta = _auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent")

    served = api_client.get("/openapi.json").json()
    assert served["info"]["version"] == "0.9.0-phase9"
    assert "/api/v1/executions/live" not in served["paths"]
    assert "/executions/live" not in served["paths"]
    summary = served["info"]["summary"]
    assert "lab/pilot" in summary.lower()
    assert "execute-on-live" in summary
    assert "Grafana/obs stays off" in summary

    incident = api_client.post(
        "/api/v1/incidents",
        headers={**alpha, "Idempotency-Key": f"inc-{uuid4().hex}"},
        json=INCIDENT_BODY,
    )
    assert incident.status_code == 201, incident.text
    incident_id = incident.json()["id"]
    assert incident.json()["tenant_id"] == str(TENANT_ALPHA_ID)

    event = api_client.post(
        "/api/v1/events",
        headers={**alpha, "Idempotency-Key": f"evt-{uuid4().hex}"},
        json={
            "source": "synthetic_lab",
            "external_id": f"pilot-{uuid4().hex[:12]}",
            "event_class": "alert",
            "severity": "critical",
            "status": "open",
            "summary": "Pilot walkthrough memory pressure",
            "resource": {"identity": "ci-lab-workload"},
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert event.status_code == 201, event.text
    assert event.json()["tenant_id"] == str(TENANT_ALPHA_ID)

    search = api_client.post(
        "/api/v1/knowledge/search",
        headers=alpha,
        json={
            "query": "memory pressure in cluster",
            "error_codes": [KB_EXACT_ERROR_CODE],
            "tenant_id": str(TENANT_BETA_ID),
            "platform": "linux",
        },
    )
    assert search.status_code == 200, search.text
    ids = [row["id"] for row in search.json()["data"]]
    assert str(KB_EXACT_ID) in ids
    assert str(KB_EXPIRED_ID) not in ids
    assert str(KB_BETA_ID) not in ids

    live = api_client.post(
        "/api/v1/executions",
        headers={**alpha, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "prod-host-1", "approval_id": str(uuid4())},
    )
    assert live.status_code in {400, 403, 409, 422}
    assert live.status_code != 201

    inventory = api_client.post(
        "/api/v1/executions",
        headers={**alpha, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "lab-win-alpha", "approval_id": str(uuid4())},
    )
    assert inventory.status_code != 201

    hidden = api_client.get(f"/api/v1/incidents/{incident_id}", headers=beta)
    assert hidden.status_code == 404
    listed = api_client.get("/api/v1/incidents", headers=beta)
    assert listed.status_code == 200
    assert incident_id not in {row["id"] for row in listed.json()["data"]}
