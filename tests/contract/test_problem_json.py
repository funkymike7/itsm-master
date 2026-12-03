"""RFC 9457 problem+json on 401/403/404."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from itsm_api.errors import PROBLEM_JSON, problem_body
from itsm_api.lab import TENANT_ALPHA_ID
from tests.contract.conftest import AUDIENCE, ISSUER, RsaKeys


def _token(keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": "lab-alpha-agent",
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


def _assert_problem(response, *, status: int, code: str) -> dict:
    assert response.status_code == status
    assert response.headers["content-type"].startswith(PROBLEM_JSON)
    body = response.json()
    assert body["type"].startswith("https://itsm.local/problems/")
    assert body["title"]
    assert body["status"] == status
    assert body["code"] == code
    assert body["correlation_id"]
    return body


@pytest.mark.unit
def test_problem_body_shape() -> None:
    body = problem_body(
        status=401,
        title="Unauthorized",
        code="unauthorized",
        detail="missing",
        instance="/api/v1/me",
        correlation_id="00000000-0000-4000-8000-000000000099",
    )
    assert body["type"] == "https://itsm.local/problems/unauthorized"
    assert set(body) >= {"type", "title", "status", "detail", "instance", "code", "correlation_id"}


@pytest.mark.unit
def test_missing_token_is_problem_401(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/me")
    body = _assert_problem(response, status=401, code="unauthorized")
    assert response.headers.get("www-authenticate", "").lower().startswith("bearer")
    assert body["instance"] == "/api/v1/me"


@pytest.mark.unit
def test_unknown_path_is_problem_404(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/does-not-exist")
    _assert_problem(response, status=404, code="not_found")


@pytest.mark.unit
def test_create_tenant_is_problem_403(api_client: TestClient, rsa_keys: RsaKeys) -> None:
    token = _token(rsa_keys)
    response = api_client.post(
        "/api/v1/tenants",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": "lab-key-01"},
        json={"slug": "tenant-gamma", "name": "Tenant Gamma"},
    )
    _assert_problem(response, status=403, code="forbidden")


@pytest.mark.integration
def test_other_tenant_is_problem_404(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    from itsm_api.lab import TENANT_BETA_ID

    token = _token(rsa_keys, tenant_id=TENANT_ALPHA_ID)
    response = api_client.get(
        f"/api/v1/tenants/{TENANT_BETA_ID}",
        headers={"Authorization": f"Bearer {token}"},
    )
    _assert_problem(response, status=404, code="not_found")


@pytest.mark.integration
def test_unknown_tenant_id_is_problem_404(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    token = _token(rsa_keys)
    response = api_client.get(
        f"/api/v1/tenants/{uuid4()}",
        headers={"Authorization": f"Bearer {token}"},
    )
    _assert_problem(response, status=404, code="not_found")
