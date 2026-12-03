from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SBOM = ROOT / ".github/sbom/itsm-master.cdx.json"
LICENSE = ROOT / "LICENSE"
NOTICE = ROOT / "NOTICE"


@pytest.mark.unit
def test_sbom_stub_is_cyclonedx_apache() -> None:
    data = json.loads(SBOM.read_text(encoding="utf-8"))
    assert data["bomFormat"] == "CycloneDX"
    assert data["specVersion"].startswith("1.")
    component = data["metadata"]["component"]
    assert component["name"] == "itsm-master"
    licenses = component["licenses"]
    ids = [row.get("license", {}).get("id") for row in licenses]
    assert "Apache-2.0" in ids
    assert data.get("x-itsm-stub") is True


@pytest.mark.unit
def test_license_and_notice_present() -> None:
    assert "Apache License" in LICENSE.read_text(encoding="utf-8")
    assert "Apache License" in NOTICE.read_text(encoding="utf-8")
