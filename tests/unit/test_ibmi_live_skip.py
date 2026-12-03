"""Live IBM i tests must skip without access and must not certify."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.unit


def test_live_module_skips_without_access_flag() -> None:
    source = (ROOT / "tests/integration/test_ibmi_live.py").read_text(encoding="utf-8")
    assert "ITSM_LIVE_IBMI" in source
    assert "ibm_i_access_unavailable" in source
    assert "ibm_i_live_read_deferred_to_CON-002" not in source
    readme = (ROOT / "connectors/ibmi/README.md").read_text(encoding="utf-8")
    assert "does **not** certify" in readme or "not** certify" in readme
    assert "XMLSERVICE" in readme
