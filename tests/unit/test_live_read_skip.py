"""Live platform modules skip unless ITSM_LIVE_* is set. IBM i is not certified."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.unit


def test_live_skip_flags_and_ibm_i_are_not_certification() -> None:
    windows = (ROOT / "tests/integration/test_live_windows.py").read_text(encoding="utf-8")
    linux = (ROOT / "tests/integration/test_live_linux.py").read_text(encoding="utf-8")
    k8s = (ROOT / "tests/integration/test_live_k8s.py").read_text(encoding="utf-8")
    cloud = (ROOT / "tests/integration/test_live_cloud.py").read_text(encoding="utf-8")
    ibmi = (ROOT / "tests/integration/test_ibmi_live.py").read_text(encoding="utf-8")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "ITSM_LIVE_WINDOWS" in windows
    assert "ITSM_LIVE_LINUX" in linux
    assert "ITSM_LIVE_K8S" in k8s
    assert "ITSM_LIVE_CLOUD" in cloud
    assert "ITSM_LIVE_IBMI" in ibmi
    assert "ibm_i_access_unavailable" in ibmi
    assert "COMPOSE_PROFILES=connectors" not in ci
    assert "connectors" in compose
    readme = (ROOT / "connectors/ibmi/README.md").read_text(encoding="utf-8")
    assert "does **not** certify" in readme
