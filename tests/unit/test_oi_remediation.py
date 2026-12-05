"""AUTO_REMEDIATION binding helpers and OpenAPI freeze. No live Execute."""

from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.errors import load_openapi
from itsm_api.modules.intelligence.remediation import (
    suggestion_is_executable,
    suggestion_is_high_confidence,
)
from itsm_api.modules.intelligence.types import HIGH_CONFIDENCE_MIN
from itsm_api.routers.events import _include_tokens

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_high_confidence_review_is_executable_metadata_only() -> None:
    assert HIGH_CONFIDENCE_MIN == 90.0
    assert suggestion_is_high_confidence(
        decision="IDENTIFIED",
        identification_score=91.0,
        auto_remediation="REVIEW",
    )
    assert suggestion_is_executable(
        decision="IDENTIFIED",
        identification_score=91.0,
        auto_remediation="CONDITIONAL",
    )


@pytest.mark.unit
def test_no_flag_and_low_score_are_not_executable() -> None:
    assert not suggestion_is_executable(
        decision="IDENTIFIED",
        identification_score=99.0,
        auto_remediation="NO",
    )
    assert not suggestion_is_high_confidence(
        decision="IDENTIFIED",
        identification_score=89.9,
        auto_remediation="REVIEW",
    )
    assert not suggestion_is_executable(
        decision="AMBIGUOUS",
        identification_score=95.0,
        auto_remediation="REVIEW",
    )


@pytest.mark.unit
def test_include_tokens_accept_remediation() -> None:
    assert _include_tokens("remediation") == {"remediation"}
    assert _include_tokens("rca,remediations") == {"rca", "remediation"}


@pytest.mark.unit
def test_openapi_stays_phase9_without_remediation_routes() -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    paths = spec.get("paths") or {}
    assert not any("/intelligence/remediations" in path for path in paths)
    yaml_text = (ROOT / "packages/api-contracts/openapi.yaml").read_text(encoding="utf-8")
    assert "0.9.0-phase9" in yaml_text
    assert "AUTO_REMEDIATION" not in yaml_text or "Execute" not in yaml_text
