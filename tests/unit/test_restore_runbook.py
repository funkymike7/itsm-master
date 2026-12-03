"""Restore-drill helpers, runbook lab RPO/RTO, and CI dump-artifact ban."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from tests.ci.restore_drill import RestoreError, _ident, with_dbname

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_with_dbname_rewrites_sqlalchemy_and_psycopg() -> None:
    sa = "postgresql+psycopg://itsm_app:x@127.0.0.1:5432/itsm"
    assert with_dbname(sa, "itsm_restore").endswith("/itsm_restore")
    assert with_dbname(sa, "itsm_restore").startswith("postgresql+psycopg://")
    pg = "postgresql://postgres:x@127.0.0.1:5432/itsm"
    assert with_dbname(pg, "postgres").endswith("/postgres")


@pytest.mark.unit
def test_restore_target_must_be_a_plain_ident() -> None:
    with pytest.raises(RestoreError):
        _ident("itsm; DROP DATABASE itsm")
    assert _ident("itsm_restore") == "itsm_restore"


@pytest.mark.unit
def test_runbook_states_lab_rpo_rto_and_defers_production() -> None:
    text = (ROOT / "docs/runbooks/backup-restore.md").read_text(encoding="utf-8")
    assert "Lab RPO" in text
    assert "last successful `pg_dump`" in text
    assert "Lab RTO" in text
    assert "Compose rebuild" in text
    assert "isolation tests" in text
    assert "Production RPO/RTO remain deferred" in text
    assert "SeaweedFS" in text
    assert "itsm_restore" in text
    assert "Do not upload dumps as CI artifacts" in text


@pytest.mark.unit
def test_ci_has_restore_job_and_does_not_upload_dumps() -> None:
    payload = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    jobs = payload["jobs"]
    assert "restore" in jobs
    restore_steps = "\n".join(
        str(step.get("run", "")) + str(step.get("uses", "")) + str(step.get("with", ""))
        for step in jobs["restore"]["steps"]
    )
    assert "test_restore_drill.py" in restore_steps
    for job in jobs.values():
        for step in job.get("steps", []):
            uses = str(step.get("uses", ""))
            if "upload-artifact" not in uses:
                continue
            path = str(step.get("with", {}).get("path", ""))
            assert ".dump" not in path
            assert "backups/" not in path
            assert "itsm-restore" not in path
