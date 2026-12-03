from __future__ import annotations

import pytest

from itsm_api.modules.cmdb.types import (
    DEFAULT_MAX_DEPTH,
    HARD_MAX_DEPTH,
    HIERARCHICAL_TYPES,
    SOURCE_PRECEDENCE,
    clamp_depth,
    source_rank,
)


@pytest.mark.unit
def test_manual_outranks_synthetic_lab() -> None:
    assert SOURCE_PRECEDENCE["manual"] > SOURCE_PRECEDENCE["synthetic_lab"]
    assert source_rank("manual") > source_rank("synthetic_lab")
    assert source_rank("synthetic_lab") > source_rank("prometheus")


@pytest.mark.unit
def test_cycle_types_exclude_connects_to() -> None:
    assert "depends_on" in HIERARCHICAL_TYPES
    assert "contains" in HIERARCHICAL_TYPES
    assert "runs_on" in HIERARCHICAL_TYPES
    assert "hosted_by" in HIERARCHICAL_TYPES
    assert "connects_to" not in HIERARCHICAL_TYPES


@pytest.mark.unit
def test_impact_depth_is_bounded() -> None:
    assert clamp_depth(None) == DEFAULT_MAX_DEPTH
    assert clamp_depth(99) == HARD_MAX_DEPTH
    assert clamp_depth(0) == 1
    assert clamp_depth(3) == 3
