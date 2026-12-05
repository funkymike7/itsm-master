"""RCA scorecard, include aliases, and OpenAPI freeze. No Execute."""

from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.errors import load_openapi
from itsm_api.modules.intelligence.impact import IMPACT_WEIGHTS
from itsm_api.modules.intelligence.rca import RCA_WEIGHTS, _combine
from itsm_api.routers.events import _include_tokens

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_rca_weights_match_spec_and_ignore_identification() -> None:
    assert RCA_WEIGHTS == {
        "diagnostic": 35,
        "topology": 20,
        "temporal": 15,
        "causal_pattern": 15,
        "counterevidence": 15,
    }
    assert sum(RCA_WEIGHTS.values()) == 100
    assert IMPACT_WEIGHTS == {
        "dependency": 35,
        "service_health": 30,
        "user_evidence": 20,
        "criticality": 15,
    }
    combined = _combine(
        {
            "diagnostic": 100.0,
            "topology": 100.0,
            "temporal": 100.0,
            "causal_pattern": 100.0,
            "counterevidence": 55.0,
        }
    )
    assert combined["coverage"] == 100.0
    assert 80.0 <= combined["score"] <= 95.0
    rca_src = (ROOT / "apps/api/src/itsm_api/modules/intelligence/rca.py").read_text(
        encoding="utf-8"
    )
    assert "intelligence.assessments" not in rca_src
    assert "identify_event" not in rca_src
    assert "identification_score" not in rca_src


@pytest.mark.unit
def test_include_tokens_accept_rca_impact_itsm_aliases() -> None:
    assert _include_tokens("graph") == {"graph"}
    assert _include_tokens("rca,impact,itsm") == {"rca", "impact", "itsm"}
    assert _include_tokens("root-causes,itsm_records") == {"rca", "itsm"}
    assert _include_tokens("graph,rca") == {"graph", "rca"}
    assert _include_tokens(None) == set()


@pytest.mark.unit
def test_openapi_stays_phase9_without_rca_routes() -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    paths = spec.get("paths") or {}
    assert not any("/root-cause" in path for path in paths)
    assert not any(path.endswith("/impact") and "/events/" in path for path in paths)
    assert not any("record_link" in path for path in paths)
    yaml_text = (ROOT / "packages/api-contracts/openapi.yaml").read_text(encoding="utf-8")
    assert "0.9.0-phase9" in yaml_text
