from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_reset_runbook_destroys_volumes_and_reseeds() -> None:
    text = (ROOT / "docs/runbooks/reset.md").read_text(encoding="utf-8")
    assert "docker compose down -v" in text
    assert "alembic" in text
    assert "itsm_api.devseed" in text
    assert "test_tenant_isolation.py" in text


@pytest.mark.unit
def test_taskfile_reset_matches_runbook() -> None:
    text = (ROOT / "Taskfile.yml").read_text(encoding="utf-8")
    assert "docker compose down -v" in text
    assert "itsm_api.devseed" in text
    assert "check_dependency_audit.py" in text
