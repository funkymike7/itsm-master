from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.ci.check_path_scope import match_path, parse_list

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "tests/ci/check_path_scope.py"


def _manifests() -> list[Path]:
    return sorted((ROOT / "tasks").glob("ITSM-FOUND-*.yaml"))


@pytest.mark.unit
def test_every_found_manifest_protects_policies() -> None:
    manifests = _manifests()
    assert manifests, "expected tasks/ITSM-FOUND-*.yaml"
    for path in manifests:
        protected = parse_list(path.read_text(encoding="utf-8"), "protected_paths")
        assert any(
            match_path("policies/execution-deny.rego", pattern) for pattern in protected
        ), f"{path.name} does not protect policies/"


@pytest.mark.unit
def test_fixture_pr_touching_policies_is_rejected() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(CHECKER),
            "--task",
            "ITSM-FOUND-007",
            "--files",
            "policies/execution-deny.rego",
            "docs/runbooks/reset.md",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "policies/execution-deny.rego is protected" in result.stderr


@pytest.mark.unit
def test_fixture_allowed_runbook_alone_is_ok() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(CHECKER),
            "--task",
            "ITSM-FOUND-007",
            "--files",
            "docs/runbooks/reset.md",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
