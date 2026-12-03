from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

import pytest

from itsm_api.lab import TENANTS, USERS

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_tenant_fixture_matches_lab_module() -> None:
    data = json.loads((ROOT / "tests/fixtures/tenants.json").read_text(encoding="utf-8"))
    by_slug = {row["slug"]: row for row in data["tenants"]}
    for tenant in TENANTS:
        row = by_slug[tenant["slug"]]
        assert UUID(row["id"]) == tenant["id"]
        assert row["name"] == tenant["name"]


@pytest.mark.unit
def test_user_fixture_matches_lab_module() -> None:
    data = json.loads((ROOT / "tests/fixtures/users.json").read_text(encoding="utf-8"))
    by_email = {row["email"]: row for row in data["users"]}
    for user in USERS:
        row = by_email[user["email"]]
        assert UUID(row["id"]) == user["id"]
        assert UUID(row["tenant_id"]) == user["tenant_id"]
        assert row["subject"] == user["subject"]
