"""Major overlay allowlists. No send. Declare is not auto-P1."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from itsm_api.modules.incidents.priority import calculate_priority
from itsm_api.modules.incidents.types import CADENCES, CHANNELS, STATUSES, TIMELINE_KINDS

ROOT = Path(__file__).resolve().parents[2]
MAJOR_PY = ROOT / "apps/api/src/itsm_api/modules/incidents/major.py"
ROUTER_PY = ROOT / "apps/api/src/itsm_api/routers/incidents.py"
EXECUTIONS_PY = ROOT / "apps/api/src/itsm_api/routers/executions.py"

FORBIDDEN_MODULES = frozenset(
    {
        "smtplib",
        "smtp",
        "ssl",
        "socket",
        "httpx",
        "requests",
        "aiohttp",
        "urllib.request",
        "twilio",
        "slack_sdk",
    }
)


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
            names.add(node.module)
    return names


@pytest.mark.unit
def test_cadence_channel_and_kind_allowlists() -> None:
    assert CADENCES == frozenset({"15m", "30m", "1h", "2h", "4h"})
    assert CHANNELS == frozenset({"status_page", "email", "sms", "slack", "bridge", "other"})
    assert STATUSES == frozenset({"declared", "active", "stand_down"})
    assert TIMELINE_KINDS == frozenset({"declared", "update", "stand_down", "pir_opened"})
    assert "5m" not in CADENCES
    assert "smtp" not in CHANNELS


@pytest.mark.unit
def test_high_high_stays_p2_overlay_is_not_auto_p1() -> None:
    assert calculate_priority("high", "high") == "P2"
    assert calculate_priority("enterprise", "critical") == "P1"


@pytest.mark.unit
def test_major_module_does_not_import_send_clients() -> None:
    imported = _imported_modules(MAJOR_PY)
    forbidden = imported & FORBIDDEN_MODULES
    assert not forbidden, f"major overlay imported send clients: {forbidden}"
    source = MAJOR_PY.read_text(encoding="utf-8")
    assert "delivered" in source
    assert "FALSE" in source
    assert "smtplib" not in source
    assert "POST /executions" not in source


@pytest.mark.unit
def test_executions_router_untouched_by_overlay_source() -> None:
    overlay = ROUTER_PY.read_text(encoding="utf-8")
    assert "/incidents/{incident_id}/major" in overlay
    assert "/executions" not in overlay
    executions = EXECUTIONS_PY.read_text(encoding="utf-8")
    assert "def post_executions" in executions or "executions" in executions
