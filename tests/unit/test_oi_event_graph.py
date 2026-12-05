"""Canonical edge types, inverse labels, and endpoint order. No Execute."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest

from itsm_api.errors import load_openapi
from itsm_api.modules.events.graph import (
    EDGE_TYPES,
    INVERSE_LABELS,
    canonicalize_endpoints,
    inverse_view_type,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_canonical_types_and_derived_inverses() -> None:
    assert "PARENT_OF" in EDGE_TYPES
    assert "CAUSES" in EDGE_TYPES
    assert "MANUALLY_RELATED" in EDGE_TYPES
    assert EDGE_TYPES["PARENT_OF"].inverse == "CHILD_OF"
    assert EDGE_TYPES["CAUSES"].inverse == "CAUSED_BY"
    assert EDGE_TYPES["POTENTIALLY_CAUSES"].inverse == "POTENTIALLY_CAUSED_BY"
    assert EDGE_TYPES["PRECEDES"].inverse == "FOLLOWS"
    assert "CHILD_OF" not in EDGE_TYPES
    assert "CAUSED_BY" not in EDGE_TYPES
    assert INVERSE_LABELS["CHILD_OF"] == "PARENT_OF"
    assert inverse_view_type("CAUSES") == "CAUSED_BY"
    assert inverse_view_type("CORRELATED_WITH") == "CORRELATED_WITH"
    graph = (ROOT / "apps/api/src/itsm_api/modules/events/graph.py").read_text(
        encoding="utf-8"
    )
    assert "intelligence.assessments" not in graph
    assert "parent_event_id" not in graph


@pytest.mark.unit
def test_symmetric_types_canonicalize_endpoint_order() -> None:
    low = uuid4()
    high = uuid4()
    if low > high:
        low, high = high, low
    spec = EDGE_TYPES["CORRELATED_WITH"]
    assert spec.direction == "SYMMETRIC"
    assert canonicalize_endpoints(high, low, spec) == (low, high)
    assert canonicalize_endpoints(low, high, spec) == (low, high)
    directed = EDGE_TYPES["CAUSES"]
    assert canonicalize_endpoints(high, low, directed) == (high, low)


@pytest.mark.unit
def test_openapi_stays_phase9_without_graph_route() -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    paths = spec.get("paths") or {}
    assert any(path.endswith("/events/{id}") for path in paths)
    assert not any("/events/" in path and "relationship" in path for path in paths)
    assert not any(path.endswith("/events/graph") for path in paths)
