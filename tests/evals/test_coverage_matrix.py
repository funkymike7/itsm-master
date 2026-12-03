"""§17 coverage matrix nodes must exist. Skip reasons stay explicit."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
MATRIX = Path(__file__).resolve().parent / "coverage_matrix.yaml"

pytestmark = pytest.mark.unit


def _nodes(row: dict) -> list[str]:
    values = [str(row["test"])]
    extra = row.get("also") or []
    values.extend(str(item) for item in extra)
    return values


def test_every_required_scenario_has_a_test_or_skip_reason() -> None:
    data = yaml.safe_load(MATRIX.read_text(encoding="utf-8"))
    disclaimer = str(data.get("disclaimer", "")).lower()
    assert "agreement" in disclaimer
    assert "correctness" in disclaimer
    assert "not equate" in disclaimer or "not correctness" in disclaimer
    names = [row["name"] for row in data["scenarios"]]
    required = {
        "Linux simulated failure",
        "Windows simulated failure",
        "Kubernetes memory pressure",
        "Duplicate alerts",
        "Out-of-order alerts",
        "Unknown error generates draft",
        "Rejected solution cannot execute",
        "Modified artifact invalidates approval",
        "Expired approval denied",
        "Target mismatch denied",
        "Failed recovery keeps incident open",
        "Provider outage",
        "Cross-tenant denial",
        "Runner unavailable",
        "Expired knowledge",
        "Duplicate execution request",
        "Prompt injection",
        "Missing audit or policy fails closed",
        "Business calendars and SLA pauses",
        "Concurrent updates",
        "Webhook replay",
        "Backup restore",
        "Accessibility",
        "IBM i live access",
    }
    assert required <= set(names)
    for row in data["scenarios"]:
        if row.get("skip_reason"):
            assert str(row["skip_reason"]).strip()
        for node in _nodes(row):
            path = node.split("::", 1)[0]
            target = ROOT / path
            assert target.is_file(), path
            if path.endswith(".py") and "::" in node:
                func = node.split("::", 1)[1]
                text = target.read_text(encoding="utf-8")
                assert f"def {func}(" in text, node
