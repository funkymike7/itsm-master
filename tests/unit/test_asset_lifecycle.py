"""Asset lifecycle allowlist. Disposed reopens only to retired. Not a CI."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from itsm_api.modules.assets.types import LIFECYCLES, TRANSITIONS

ROOT = Path(__file__).resolve().parents[2]
SERVICE = ROOT / "apps/api/src/itsm_api/modules/assets/service.py"


@pytest.mark.unit
def test_lifecycle_transitions_and_disposed_reopen() -> None:
    assert LIFECYCLES == (
        "ordered",
        "received",
        "in_use",
        "in_repair",
        "retired",
        "disposed",
    )
    assert TRANSITIONS["ordered"] == frozenset({"received"})
    assert TRANSITIONS["received"] == frozenset({"in_use", "retired"})
    assert TRANSITIONS["in_use"] == frozenset({"in_repair", "retired"})
    assert TRANSITIONS["in_repair"] == frozenset({"in_use", "retired"})
    assert TRANSITIONS["retired"] == frozenset({"disposed"})
    assert TRANSITIONS["disposed"] == frozenset({"retired"})
    assert "in_use" not in TRANSITIONS["disposed"]
    assert "ordered" not in TRANSITIONS["disposed"]


@pytest.mark.unit
def test_asset_service_does_not_import_discovery_or_execute() -> None:
    tree = ast.parse(SERVICE.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    forbidden = names & {"socket", "httpx", "requests", "boto3", "smtplib"}
    assert not forbidden
    source = SERVICE.read_text(encoding="utf-8")
    assert "cmdb.assets" in source
    assert "POST /executions" not in source
    assert "/cmdb/items" not in source
