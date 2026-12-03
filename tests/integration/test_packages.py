"""Package registry: immutability, tenant isolation, inert drafts, no execute."""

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
    PKG_R0_BETA_ID,
    PKG_R0_DISPLAY,
    PKG_R0_ID,
    PKG_R0_KEY,
    TENANT_ALPHA_ID,
    TENANT_BETA_ID,
)
from itsm_api.main import app
from itsm_api.modules.automation.types import digest_sha256, r0_lab_body
from itsm_api.tenancy import set_tenant_guc_psycopg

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
    email = (
        "beta.agent@lab.itsm.local"
        if tenant_id == TENANT_BETA_ID
        else "alpha.agent@lab.itsm.local"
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
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def _draft_body(suffix: str) -> dict:
    body = r0_lab_body(documentation=f"Draft package {suffix} is inert.\n")
    body["package_key"] = f"lab.linux.draft-{suffix}"
    body["version"] = "1.0.0"
    return body


def test_seeded_r0_template_is_inert_and_hashed(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get(f"/api/v1/packages/{PKG_R0_ID}", headers=_auth(rsa_keys))
    assert response.status_code == 200
    payload = response.json()
    assert payload["display_id"] == PKG_R0_DISPLAY
    assert payload["package_key"] == PKG_R0_KEY
    assert payload["lifecycle"] == "approved_template"
    assert payload["risk"] == "R0"
    assert payload["timeout_seconds"] == 120
    assert payload["rollback_applicability"] == "not_applicable"
    assert payload["allowed_environments"] == ["lab"]
    assert payload["template"] is not None
    files = payload["files"]
    assert "implementation/collect.py" in files
    assert "inert" in files["implementation/collect.py"]
    assert payload["digest_sha256"] == digest_sha256(files)
    assert payload["digest_algorithm"] == "sha256"

    beta = api_client.get(
        f"/api/v1/packages/{PKG_R0_BETA_ID}", headers=_auth(rsa_keys)
    )
    assert beta.status_code == 404
    assert beta.json()["code"] == "not_found"

    other = api_client.get(
        f"/packages/{PKG_R0_ID}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert other.status_code == 404

    listed = api_client.get("/api/v1/packages", headers=_auth(rsa_keys))
    assert listed.status_code == 200
    ids = {row["id"] for row in listed.json()["data"]}
    assert str(PKG_R0_ID) in ids
    assert str(PKG_R0_BETA_ID) not in ids

    beta_pkg = api_client.get(
        f"/api/v1/packages/{PKG_R0_BETA_ID}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta_pkg.status_code == 200
    assert beta_pkg.json()["display_id"] == PKG_R0_DISPLAY
    assert beta_pkg.json()["digest_sha256"] != payload["digest_sha256"]


def test_create_revision_is_immutable_and_does_not_execute(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    suffix = uuid4().hex[:8]
    created = api_client.post(
        "/api/v1/packages",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pkg-{suffix}-create"},
        json={**_draft_body(suffix), "tenant_id": str(TENANT_BETA_ID)},
    )
    assert created.status_code == 201
    package = created.json()
    assert package["lifecycle"] == "draft"
    assert package["tenant_id"] == str(TENANT_ALPHA_ID)
    package_id = package["id"]
    first_revision = package["current_revision_id"]
    first_digest = package["digest_sha256"]

    replay = api_client.post(
        "/packages",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pkg-{suffix}-create"},
        json=_draft_body(suffix),
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == package_id

    mismatch = api_client.post(
        "/api/v1/packages",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pkg-{suffix}-bad"},
        json={**_draft_body(f"{suffix}-bad"), "digest": "0" * 64},
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["code"] == "integrity_mismatch"

    revised_body = _draft_body(suffix)
    revised_body["version"] = "1.1.0"
    revised_body["files"]["documentation.md"] = f"Revised draft {suffix}.\n"
    revised = api_client.post(
        f"/api/v1/packages/{package_id}/revisions",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pkg-{suffix}-rev"},
        json=revised_body,
    )
    assert revised.status_code == 201
    revision = revised.json()
    assert revision["version"] == "1.1.0"
    assert revision["digest_sha256"] != first_digest
    assert revision["id"] != first_revision

    original = api_client.get(
        f"/api/v1/packages/{package_id}/revisions/{first_revision}",
        headers=_auth(rsa_keys),
    )
    assert original.status_code == 200
    assert original.json()["digest_sha256"] == first_digest
    assert original.json()["version"] == "1.0.0"

    current = api_client.get(f"/api/v1/packages/{package_id}", headers=_auth(rsa_keys))
    assert current.json()["current_revision_id"] == revision["id"]
    assert current.json()["digest_sha256"] == revision["digest_sha256"]

    executions = api_client.post(
        "/api/v1/executions",
        headers=_auth(rsa_keys),
        json={
            "package_id": package_id,
            "revision_id": revision["id"],
            "target_id": "ci-lab-workload",
            "parameters": {},
        },
    )
    assert executions.status_code == 400
    assert executions.json()["code"] == "missing_idempotency_key"

    missing = api_client.post(
        "/api/v1/packages",
        headers={**_auth(rsa_keys), "Idempotency-Key": f"pkg-{suffix}-empty"},
        json={"package_key": "lab.linux.missing", "version": "1.0.0"},
    )
    assert missing.status_code == 400
    assert missing.json()["code"] == "invalid_request"

    actions: set[str] = set()
    cursor = None
    while True:
        params: dict[str, str] = {"page[size]": "200"}
        if cursor:
            params["page[cursor]"] = cursor
        events = api_client.get(
            "/api/v1/audit/events", headers=_auth(rsa_keys), params=params
        )
        payload = events.json()
        actions.update(row["action"] for row in payload["data"])
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    assert "remediation.package_created" in actions
    assert "remediation.package_revised" in actions

    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "UPDATE automation.revisions SET digest_sha256 = %s WHERE id = %s",
                ["0" * 64, first_revision],
            )
        conn.rollback()
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        outbox = conn.execute(
            """
            SELECT event_type FROM integration.outbox
            WHERE tenant_id = %s AND event_type IN ('package.created', 'package.revised')
            """,
            [TENANT_ALPHA_ID],
        ).fetchall()
        types = {row[0] for row in outbox}
        assert "package.created" in types
        assert "package.revised" in types
