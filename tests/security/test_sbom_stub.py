"""Generated CycloneDX SBOM is not a stub (D76). Filename kept for path continuity."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.security.generate_sbom import SBOM_PATH, build_bom

ROOT = Path(__file__).resolve().parents[2]
LICENSE = ROOT / "LICENSE"
NOTICE = ROOT / "NOTICE"


@pytest.mark.unit
def test_sbom_matches_lockfiles_and_is_not_a_stub() -> None:
    committed = json.loads(SBOM_PATH.read_text(encoding="utf-8"))
    built = build_bom()
    assert committed["bomFormat"] == "CycloneDX"
    assert committed["specVersion"].startswith("1.6")
    assert "x-itsm-stub" not in committed
    assert "x-itsm-stub" not in built
    licenses = committed["metadata"]["component"]["licenses"]
    ids = [row.get("license", {}).get("id") for row in licenses]
    assert "Apache-2.0" in ids
    committed_purls = {row["purl"] for row in committed["components"]}
    built_purls = {row["purl"] for row in built["components"]}
    assert committed_purls == built_purls
    assert any(purl.startswith("pkg:pypi/fastapi@") for purl in committed_purls)
    assert any("pkg:npm/" in purl and "next@" in purl for purl in committed_purls)
    assert len(committed["components"]) >= 20


@pytest.mark.unit
def test_license_and_notice_present() -> None:
    assert "Apache License" in LICENSE.read_text(encoding="utf-8")
    assert "Apache License" in NOTICE.read_text(encoding="utf-8")
