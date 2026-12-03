"""G9 recovered statuses and simulated failure fixture names."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "connectors"))

from _sdk.contract import TargetRef  # noqa: E402
from _sdk.mock import (  # noqa: E402
    K8S_PRESSURE_ID,
    LINUX_FAILURE_ID,
    WINDOWS_FAILURE_ID,
    MockAdapter,
)

from itsm_api.modules.execution.runner import simulated_failure_ids  # noqa: E402
from itsm_api.modules.execution.types import RECOVERED_STATUSES  # noqa: E402

pytestmark = pytest.mark.unit


def test_simulated_linux_windows_k8s_fixtures_are_names_only() -> None:
    linux, windows, k8s = simulated_failure_ids()
    assert linux == LINUX_FAILURE_ID
    assert windows == WINDOWS_FAILURE_ID
    assert k8s == K8S_PRESSURE_ID
    adapter = MockAdapter()
    for target_id in (linux, windows, k8s):
        diagnostics = adapter.collect_diagnostics(TargetRef(target_id=target_id))
        assert diagnostics.status == "degraded"
        assert diagnostics.mutated is False
        outcome = adapter.validate_outcome(TargetRef(target_id=target_id))
        assert outcome.recovered is False
        assert outcome.independent is True


def test_healthy_is_recovered_for_g9() -> None:
    assert "healthy" in RECOVERED_STATUSES
    adapter = MockAdapter()
    adapter._targets["ci-lab-workload-r1"]["status"] = "healthy"
    outcome = adapter.validate_outcome(TargetRef(target_id="ci-lab-workload-r1"))
    assert outcome.recovered is True
