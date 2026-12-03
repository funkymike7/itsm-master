from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from tests.security.check_dependency_audit import evaluate, pip_findings, pnpm_findings

ROOT = Path(__file__).resolve().parents[2]
TRIAGE = ROOT / "docs/runbooks/audit-triage.json"
CI = ROOT / ".github/workflows/ci.yml"


@pytest.mark.unit
def test_empty_reports_with_empty_triage_pass() -> None:
    errors = evaluate([], {"ignored": []}, as_of=date(2026, 12, 2))
    assert errors == []


@pytest.mark.unit
def test_untriaged_finding_fails() -> None:
    findings = [{"id": "CVE-2024-0001", "ecosystem": "pip", "package": "example", "aliases": []}]
    errors = evaluate(findings, {"ignored": []}, as_of=date(2026, 12, 2))
    assert any("untriaged" in item for item in errors)


@pytest.mark.unit
def test_expired_ignore_fails() -> None:
    findings = [{"id": "CVE-2024-0001", "ecosystem": "pip", "package": "example", "aliases": []}]
    triage = {
        "ignored": [
            {
                "id": "CVE-2024-0001",
                "ecosystem": "pip",
                "package": "example",
                "until": "2020-01-01",
                "reason": "stale",
            }
        ]
    }
    errors = evaluate(findings, triage, as_of=date(2026, 12, 2))
    assert any("expired ignore" in item for item in errors)


@pytest.mark.unit
def test_current_ignore_passes() -> None:
    findings = [{"id": "CVE-2024-0001", "ecosystem": "pip", "package": "example", "aliases": []}]
    triage = {
        "ignored": [
            {
                "id": "CVE-2024-0001",
                "ecosystem": "pip",
                "package": "example",
                "until": "2027-06-01",
                "reason": "pin bump scheduled",
            }
        ]
    }
    assert evaluate(findings, triage, as_of=date(2026, 12, 2)) == []


@pytest.mark.unit
def test_pip_and_pnpm_parsers() -> None:
    pip_report = {
        "dependencies": [
            {
                "name": "demo",
                "vulns": [{"id": "CVE-1", "aliases": ["GHSA-1"]}],
            }
        ]
    }
    pnpm_report = {
        "advisories": {
            "1": {
                "github_advisory_id": "GHSA-2",
                "cves": ["CVE-2"],
                "module_name": "leftpad",
            }
        }
    }
    pip = pip_findings(pip_report)
    pnpm = pnpm_findings(pnpm_report)
    assert pip[0]["id"] == "CVE-1"
    assert pnpm[0]["package"] == "leftpad"


@pytest.mark.unit
def test_committed_triage_is_valid_json() -> None:
    data = json.loads(TRIAGE.read_text(encoding="utf-8"))
    assert isinstance(data.get("ignored"), list)
    assert data.get("last_reviewed")


@pytest.mark.unit
def test_ci_does_not_continue_on_audit_error() -> None:
    text = CI.read_text(encoding="utf-8")
    assert "job: audit" in text or "\n  audit:" in text
    assert "pip-audit" in text
    assert "pnpm audit" in text
    assert "continue-on-error" not in text
    assert "|| true" not in text
    assert "check_dependency_audit.py" in text
