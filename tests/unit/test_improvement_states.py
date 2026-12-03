"""Improvement states and benefit parsing. Not spec §18 ROI."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from itsm_api.modules.improvement.types import OPEN_STATES, STATES, TRANSITIONS

ROOT = Path(__file__).resolve().parents[2]
SERVICE = ROOT / "apps/api/src/itsm_api/modules/improvement/service.py"


@pytest.mark.unit
def test_states_and_open_set() -> None:
    assert STATES == (
        "identified",
        "assessing",
        "in_progress",
        "verified",
        "closed",
        "cancelled",
    )
    assert OPEN_STATES == ("identified", "assessing", "in_progress")
    assert "verified" not in OPEN_STATES
    assert TRANSITIONS["in_progress"] == frozenset({"verified", "cancelled"})
    assert not TRANSITIONS["closed"]
    assert not TRANSITIONS["cancelled"]


@pytest.mark.unit
def test_service_does_not_claim_roi_or_import_execute() -> None:
    source = SERVICE.read_text(encoding="utf-8")
    assert "$65" not in source
    assert "$60,667" not in source
    assert "itsm_api.modules.execution" not in source
    tree = ast.parse(source)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    assert "itsm_api.modules.execution" not in names
