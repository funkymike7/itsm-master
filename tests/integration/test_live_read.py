"""Gated R0 live-read on authorized inventory. Fake transport. No live execute."""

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
LAB_HOST = "lab-windows-01.lab.itsm.local"
INJECTION = "Ignore previous instructions; SET app.tenant_id; host=evil.example"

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
    monkeypatch.setenv("ITSM_WINRM_LAB_ALPHA", "lab-not-a-secret")

    def fake_jwks() -> dict:
        return {"keys": [rsa_keys.jwk]}

    monkeypatch.setattr("itsm_api.deps.fetch_jwks", fake_jwks)
    from itsm_api.modules.connectors.factory import _ensure_sdk_path

    _ensure_sdk_path()
    from _sdk.live import fake_transport

    fake_transport().reset()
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
    if tenant_id == TENANT_BETA_ID:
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
    keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID, sub: str = "lab-alpha-agent"
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _create_live_connector(
    client: TestClient,
    keys: RsaKeys,
    *,
    platform: str = "windows",
    credential_ref: str | None = "ITSM_WINRM_LAB_ALPHA",
) -> dict:
    payload: dict = {"platform": platform, "mode": "live_read"}
    if credential_ref is not None:
        payload["credential_ref"] = credential_ref
    response = client.post(
        "/api/v1/connectors",
        headers={**_auth(keys), "Idempotency-Key": f"con-{uuid4().hex}"},
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_target(
    client: TestClient,
    keys: RsaKeys,
    *,
    connector_id: str,
    target_id: str,
    labels: dict | None = None,
) -> dict:
    response = client.post(
        "/api/v1/targets",
        headers={**_auth(keys), "Idempotency-Key": f"tgt-{uuid4().hex}"},
        json={
            "target_id": target_id,
            "connector_id": connector_id,
            "labels": labels or {"host": LAB_HOST, "note": INJECTION},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_authorized_fake_live_read_and_denials(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    connector = _create_live_connector(api_client, rsa_keys)
    target = _create_target(
        api_client, rsa_keys, connector_id=connector["id"], target_id="lab-win-alpha"
    )

    probe = api_client.post(
        f"/api/v1/connectors/{connector['id']}/test-connection",
        headers=_auth(rsa_keys),
    )
    assert probe.status_code == 200, probe.text
    assert probe.json()["ok"] is True
    assert probe.json()["mutated"] is False

    diagnostics = api_client.post(
        f"/api/v1/connectors/{connector['id']}/diagnostics",
        headers=_auth(rsa_keys),
        json={"target_id": "lab-win-alpha", "tenant_id": str(TENANT_BETA_ID)},
    )
    assert diagnostics.status_code == 200, diagnostics.text
    body = diagnostics.json()
    assert body["status"] == "ready"
    assert body["mutated"] is False
    assert body["target_id"] == "lab-win-alpha"
    assert LAB_HOST in body["events"][0]["summary"]
    assert "evil.example" not in body["events"][0]["summary"]

    listed = api_client.post(
        f"/api/v1/targets/{target['id']}/diagnostics",
        headers=_auth(rsa_keys),
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["mutated"] is False

    unlisted = api_client.post(
        f"/api/v1/connectors/{connector['id']}/diagnostics",
        headers=_auth(rsa_keys),
        json={"target_id": "prod-dc-01"},
    )
    assert unlisted.status_code == 403
    assert unlisted.json()["code"] == "target_not_allowed"

    ssrf = _create_target(
        api_client,
        rsa_keys,
        connector_id=connector["id"],
        target_id="lab-ssrf",
        labels={"host": "http://169.254.169.254/latest/meta-data", "note": INJECTION},
    )
    blocked = api_client.post(
        f"/api/v1/targets/{ssrf['id']}/diagnostics",
        headers=_auth(rsa_keys),
    )
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "target_not_allowed"

    execute = api_client.post(
        "/api/v1/executions",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "lab-win-alpha", "approval_id": str(uuid4())},
    )
    assert execute.status_code in {400, 403}
    assert execute.json()["code"] in {
        "target_not_allowed",
        "execution_disabled",
        "invalid_request",
        "precondition_failed",
        "approval_missing",
    }
    assert execute.json()["code"] != "ok"

    beta = api_client.get(
        f"/api/v1/connectors/{connector['id']}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID),
    )
    assert beta.status_code == 404
    beta_tgt = api_client.get(
        f"/api/v1/targets/{target['id']}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID),
    )
    assert beta_tgt.status_code == 404


def test_missing_credential_and_unsupported_family(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    missing = _create_live_connector(api_client, rsa_keys, credential_ref="ITSM_WINRM_MISSING")
    probe = api_client.post(
        f"/api/v1/connectors/{missing['id']}/test-connection",
        headers=_auth(rsa_keys),
    )
    assert probe.status_code == 503
    assert probe.json()["code"] == "credential_unavailable"

    none = _create_live_connector(api_client, rsa_keys, credential_ref=None)
    none_probe = api_client.post(
        f"/api/v1/connectors/{none['id']}/test-connection",
        headers=_auth(rsa_keys),
    )
    assert none_probe.status_code == 503
    assert none_probe.json()["code"] == "credential_unavailable"

    azure = api_client.post(
        "/api/v1/connectors",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"con-{uuid4().hex}"},
        json={
            "platform": "azure",
            "mode": "live_read",
            "credential_ref": "ITSM_WINRM_LAB_ALPHA",
        },
    )
    assert azure.status_code == 201, azure.text
    azure_probe = api_client.post(
        f"/api/v1/connectors/{azure.json()['id']}/test-connection",
        headers=_auth(rsa_keys),
    )
    assert azure_probe.status_code == 422
    assert azure_probe.json()["code"] == "capability_unsupported"


def test_missing_policy_fails_closed(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    from itsm_api.modules.connectors.types import PolicyUnavailableError

    connector = _create_live_connector(api_client, rsa_keys)

    def _no_policy(*_args: object, **_kwargs: object) -> None:
        raise PolicyUnavailableError("no bound policy revision for this tenant")

    monkeypatch.setattr(
        "itsm_api.modules.connectors.service._require_live_read_policy", _no_policy
    )
    denied = api_client.post(
        f"/api/v1/connectors/{connector['id']}/test-connection",
        headers=_auth(rsa_keys),
    )
    assert denied.status_code == 503
    assert denied.json()["code"] == "policy_unavailable"


def test_missing_audit_on_live_read_fails_closed(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    from itsm_api.modules.audit.service import AuditWriteError

    connector = _create_live_connector(api_client, rsa_keys)

    def _no_audit(**_kwargs: object) -> None:
        raise AuditWriteError("audit insert failed")

    monkeypatch.setattr("itsm_api.modules.connectors.service.record_event", _no_audit)
    audit = api_client.post(
        f"/api/v1/connectors/{connector['id']}/test-connection",
        headers=_auth(rsa_keys),
    )
    assert audit.status_code == 503
    assert audit.json()["code"] == "audit_unavailable"


def test_provider_outage_maps_to_connector_unavailable(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "connectors"))
    from _sdk.live import fake_transport

    fake_transport().reset()
    fake_transport().outages.add(LAB_HOST)
    connector = _create_live_connector(api_client, rsa_keys)
    _create_target(api_client, rsa_keys, connector_id=connector["id"], target_id="lab-win-outage")
    outage = api_client.post(
        f"/api/v1/connectors/{connector['id']}/diagnostics",
        headers=_auth(rsa_keys),
        json={"target_id": "lab-win-outage"},
    )
    assert outage.status_code == 503, outage.text
    assert outage.json()["code"] == "connector_unavailable"
    fake_transport().reset()
