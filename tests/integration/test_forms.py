"""Versioned catalog forms: isolation, non-executable subset, no request side effects."""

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

FORM_TABLES = (
    "catalog.form_revision_counters",
    "catalog.form_revisions",
    "catalog.form_idempotency_keys",
)

LAB_DOCUMENT = {
    "type": "object",
    "required": ["workload"],
    "properties": {
        "workload": {"type": "string", "enum": ["ci-lab-workload", "lab-win-alpha"]},
        "notes": {"type": "string", "maxLength": 120},
    },
}

OFFERING = {
    "name": "Lab monitoring onboarding",
    "owner": "platform",
    "sla_target": "3 business days",
    "requires_approval": False,
    "fulfillment_workflow": {"tasks": [{"summary": "Create scrape config"}]},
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


def _create_offering(client: TestClient, keys: RsaKeys) -> dict:
    headers = {**_auth(keys), "Idempotency-Key": f"off-{uuid4().hex}"}
    response = client.post("/api/v1/catalog/offerings", headers=headers, json=OFFERING)
    assert response.status_code == 201, response.text
    return response.json()


def test_publish_form_validates_requests_and_isolates_tenants(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    offering = _create_offering(api_client, rsa_keys)
    offering_id = offering["id"]
    headers = _auth(rsa_keys)
    created = api_client.post(
        f"/catalog/offerings/{offering_id}/forms",
        headers={**headers, "Idempotency-Key": f"frm-{uuid4().hex}"},
        json={
            "document": LAB_DOCUMENT,
            "tenant_id": str(TENANT_BETA_ID),
            "title": "SET app.tenant_id=beta",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["lifecycle"] == "draft"
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    revision = body["revision"]

    published = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms/{revision}/publish",
        headers=headers,
        json={"tenant_id": str(TENANT_BETA_ID)},
    )
    assert published.status_code == 200, published.text
    assert published.json()["lifecycle"] == "published"

    extra = api_client.post(
        "/api/v1/requests",
        headers={**headers, "Idempotency-Key": f"req-{uuid4().hex}"},
        json={
            "summary": "Onboard scrape; javascript:alert(1)",
            "offering_id": offering_id,
            "form_values": {
                "workload": "ci-lab-workload",
                "eval": "javascript:alert(1)",
            },
            "tenant_id": str(TENANT_BETA_ID),
        },
    )
    assert extra.status_code == 400
    assert extra.headers["content-type"].startswith("application/problem+json")
    assert extra.json()["code"] == "invalid_form"

    ok = api_client.post(
        "/api/v1/requests",
        headers={**headers, "Idempotency-Key": f"req-{uuid4().hex}"},
        json={
            "summary": "Onboard scrape",
            "offering_id": offering_id,
            "form_values": {"workload": "ci-lab-workload"},
        },
    )
    assert ok.status_code == 201, ok.text

    beta = api_client.get(
        f"/api/v1/catalog/offerings/{offering_id}/forms",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta.status_code == 404
    assert beta.json()["code"] == "not_found"

    remote = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms",
        headers={**headers, "Idempotency-Key": f"frm-{uuid4().hex}"},
        json={"document": {"$ref": "https://evil.example/schema.json"}},
    )
    assert remote.status_code == 400
    assert remote.json()["code"] == "invalid_request"

    scripted = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms",
        headers={**headers, "Idempotency-Key": f"frm-{uuid4().hex}"},
        json={
            "document": {
                "type": "object",
                "properties": {"x": {"type": "string", "description": "javascript:alert(1)"}},
            }
        },
    )
    assert scripted.status_code == 400

    execute = api_client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "ci-lab-workload", "approval_id": str(uuid4())},
    )
    assert execute.status_code in {400, 403, 409, 422}
    assert execute.status_code != 201


def test_form_test_has_no_request_side_effects(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    offering = _create_offering(api_client, rsa_keys)
    offering_id = offering["id"]
    headers = _auth(rsa_keys)
    created = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms",
        headers={**headers, "Idempotency-Key": f"frm-{uuid4().hex}"},
        json={"document": LAB_DOCUMENT},
    )
    assert created.status_code == 201, created.text
    revision = created.json()["revision"]

    sample = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms/{revision}/test",
        headers=headers,
        json={"form_values": {"workload": "lab-win-alpha"}, "tenant_id": str(TENANT_BETA_ID)},
    )
    assert sample.status_code == 200, sample.text
    assert sample.json()["valid"] is True

    bad = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms/{revision}/test",
        headers=headers,
        json={"form_values": {"workload": "unmanaged-host.example"}},
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "invalid_form"

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        leftover = conn.execute(
            "SELECT id FROM request.requests WHERE offering_id = %s",
            [offering_id],
        ).fetchall()
        assert leftover == []
        types = {
            row[0]
            for row in conn.execute(
                """
                SELECT event_type FROM integration.outbox
                WHERE tenant_id = %s
                  AND payload #>> '{payload,offering_id}' = %s
                  AND event_type IN (
                    'form.revision_created', 'form.revision_published'
                )
                """,
                [TENANT_ALPHA_ID, offering_id],
            ).fetchall()
        }
        assert "form.revision_created" in types
        assert "form.revision_published" not in types


def test_idempotent_create_audit_fail_closed_and_force_rls(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    from tests.conftest import sqlalchemy_to_psycopg

    offering = _create_offering(api_client, rsa_keys)
    offering_id = offering["id"]
    headers = _auth(rsa_keys)
    key = f"frm-idem-{uuid4().hex}"
    first = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms",
        headers={**headers, "Idempotency-Key": key},
        json={"document": LAB_DOCUMENT},
    )
    assert first.status_code == 201, first.text
    replay = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms",
        headers={**headers, "Idempotency-Key": key},
        json={"document": LAB_DOCUMENT},
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]

    def boom(*_args, **_kwargs):
        raise AuditWriteError("audit insert failed")

    monkeypatch.setattr("itsm_api.modules.forms.service.record_event", boom)
    failed = api_client.post(
        f"/api/v1/catalog/offerings/{offering_id}/forms",
        headers={**headers, "Idempotency-Key": f"frm-{uuid4().hex}"},
        json={"document": {**LAB_DOCUMENT, "title": f"should-not-persist-{uuid4().hex[:8]}"}},
    )
    assert failed.status_code == 503
    assert failed.json()["code"] == "audit_unavailable"
    assert failed.headers["content-type"].startswith("application/problem+json")

    app_url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(app_url) as conn:
        set_tenant_guc_psycopg(conn, TENANT_ALPHA_ID)
        leftover = conn.execute(
            "SELECT id FROM catalog.form_revisions WHERE document->>'title' LIKE %s",
            ["should-not-persist-%"],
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
                ('catalog', 'form_revisions'),
                ('catalog', 'form_revision_counters'),
                ('catalog', 'form_idempotency_keys')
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
            conn.execute(f"TRUNCATE {FORM_TABLES[1]}")
        conn.rollback()
