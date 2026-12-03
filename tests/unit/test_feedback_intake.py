"""Issue templates and SECURITY.md. Intake only. No live execute."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / ".github/ISSUE_TEMPLATE"

pytestmark = pytest.mark.unit


def _load(name: str) -> tuple[str, dict]:
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    return text, yaml.safe_load(text)


def test_issue_templates_exist_and_stay_lab_only() -> None:
    defect_text, defect = _load("lab-defect.yml")
    safety_text, safety = _load("safety.yml")
    docs_text, docs = _load("docs.yml")
    config = yaml.safe_load((TEMPLATES / "config.yml").read_text(encoding="utf-8"))

    assert defect["name"]
    assert safety["name"]
    assert docs["name"]
    assert "tenant-alpha" in defect_text
    assert "tenant-beta" in defect_text
    assert "mock" in defect_text.lower()
    assert "live" in defect_text.lower()
    assert "do not ask for live" in defect_text.lower()
    assert "not ask to enable live execute as a fix" in safety_text.lower()
    assert "not authorization" in safety_text.lower()
    assert "llm shell" in safety_text.lower()
    assert "tenant-alpha" in safety_text
    assert "tenant-beta" in docs_text
    assert "do not ask for live execute" in docs_text.lower()
    for blob in (defect_text, safety_text, docs_text):
        assert "smtp" not in blob.lower()
        assert "slack" not in blob.lower()
        assert "telemetry" not in blob.lower()
        assert "in-app" not in blob.lower()

    charter = (ROOT / "docs/runbooks/pilot.md").read_text(encoding="utf-8")
    assert "lab-defect.yml" in charter
    assert "safety.yml" in charter
    assert "docs.yml" in charter
    assert "SECURITY.md" in charter
    assert "Do not start Phase 10" in charter
    assert "not production" in charter.lower()

    contact = " ".join(
        str(item.get("about", "")) for item in config.get("contact_links") or []
    ).lower()
    assert "lab/pilot" in contact or "not production" in contact
    assert config.get("contact_links")


def test_security_md_names_owner_and_forbids_secrets() -> None:
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    lower = text.lower()
    assert "Michael Funke" in text
    assert "funkymike7" in lower
    assert "no" in lower and "bounty" in lower
    assert "no production sla" in lower
    assert "secret" in lower
    assert "customer" in lower
    assert "live" in lower and "execute" in lower
    assert "smtp" not in lower
    assert "slack" not in lower
