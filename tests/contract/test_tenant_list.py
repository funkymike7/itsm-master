"""Cursor pagination on GET /tenants. Never offset."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.routers.tenants import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, encode_cursor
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


def _auth(keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id)}"}


@pytest.mark.unit
def test_page_size_defaults_and_cap() -> None:
    assert DEFAULT_PAGE_SIZE == 50
    assert MAX_PAGE_SIZE == 200


@pytest.mark.integration
def test_list_tenants_returns_caller_tenant_only(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get("/api/v1/tenants", headers=_auth(rsa_keys))
    assert response.status_code == 200
    body = response.json()
    assert body["next_cursor"] is None
    assert len(body["data"]) == 1
    tenant = body["data"][0]
    assert tenant["id"] == str(TENANT_ALPHA_ID)
    assert tenant["slug"] == "tenant-alpha"
    assert tenant["name"] == "Tenant Alpha"
    assert tenant["record_version"] >= 1
    assert str(TENANT_BETA_ID) not in {row["id"] for row in body["data"]}


@pytest.mark.integration
def test_list_tenants_alias_without_prefix(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get("/tenants", headers=_auth(rsa_keys))
    assert response.status_code == 200
    assert response.json()["data"][0]["id"] == str(TENANT_ALPHA_ID)


@pytest.mark.integration
def test_get_own_tenant(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get(
        f"/api/v1/tenants/{TENANT_ALPHA_ID}",
        headers=_auth(rsa_keys),
    )
    assert response.status_code == 200
    assert response.json()["slug"] == "tenant-alpha"


@pytest.mark.integration
def test_page_size_over_max_is_400(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get(
        "/api/v1/tenants",
        headers=_auth(rsa_keys),
        params={"page[size]": 201},
    )
    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "invalid_page_size"


@pytest.mark.integration
def test_page_size_zero_is_400(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get(
        "/api/v1/tenants",
        headers=_auth(rsa_keys),
        params={"page[size]": 0},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_page_size"


@pytest.mark.integration
def test_cursor_past_last_row_is_empty(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get(
        "/api/v1/tenants",
        headers=_auth(rsa_keys),
        params={"page[cursor]": encode_cursor(TENANT_ALPHA_ID), "page[size]": 50},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["data"] == []
    assert body["next_cursor"] is None


@pytest.mark.integration
def test_invalid_cursor_is_400(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get(
        "/api/v1/tenants",
        headers=_auth(rsa_keys),
        params={"page[cursor]": "not-a-cursor"},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_page_cursor"


@pytest.mark.integration
def test_query_tenant_id_is_ignored(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    response = api_client.get(
        "/api/v1/tenants",
        headers=_auth(rsa_keys),
        params={"tenant_id": str(TENANT_BETA_ID)},
    )
    assert response.status_code == 200
    assert response.json()["data"][0]["id"] == str(TENANT_ALPHA_ID)
