"""Lab-only releases. Unmanaged hosts rejected. Not execute."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from itsm_api.modules.releases.types import (
    ENVIRONMENTS,
    STATES,
    TRANSITIONS,
    ReleaseValidationError,
    validate_target_ref,
)

ROOT = Path(__file__).resolve().parents[2]
SERVICE = ROOT / "apps/api/src/itsm_api/modules/releases/service.py"


@pytest.mark.unit
def test_lab_environment_and_terminal_deployed() -> None:
    assert ENVIRONMENTS == frozenset({"lab"})
    assert "prod" not in ENVIRONMENTS
    assert STATES == ("planned", "in_progress", "deployed", "failed", "cancelled")
    assert TRANSITIONS["planned"] == frozenset({"in_progress", "cancelled"})
    assert TRANSITIONS["in_progress"] == frozenset({"deployed", "failed", "cancelled"})
    assert TRANSITIONS["deployed"] == frozenset()


@pytest.mark.unit
def test_target_ref_allows_lab_labels_and_rejects_hosts() -> None:
    assert validate_target_ref("lab-win-alpha") == "lab-win-alpha"
    assert validate_target_ref("ci-lab-workload") == "ci-lab-workload"
    assert validate_target_ref("ns/lab-slice-prometheus") == "ns/lab-slice-prometheus"
    assert validate_target_ref("lab-windows-01.lab.itsm.local") == "lab-windows-01.lab.itsm.local"
    for bad in (
        "https://evil.example/apply",
        "127.0.0.1",
        "169.254.169.254",
        "localhost",
        "root@lab-windows-01.lab.itsm.local",
        "kubectl apply -f",
        "prod.example.com",
    ):
        with pytest.raises(ReleaseValidationError):
            validate_target_ref(bad)


@pytest.mark.unit
def test_release_service_does_not_import_execute_or_connectors() -> None:
    tree = ast.parse(SERVICE.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
            names.add(node.module)
    forbidden = names & {"socket", "httpx", "requests", "boto3", "kubernetes", "subprocess"}
    assert not forbidden
    source = SERVICE.read_text(encoding="utf-8")
    assert "mutated" in source
    assert "FALSE" in source
    assert "itsm_api.modules.execution" not in source
    assert "POST /executions" not in source
