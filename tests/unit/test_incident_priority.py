from __future__ import annotations

import pytest

from itsm_api.modules.incidents.priority import (
    PriorityError,
    calculate_priority,
    canonicalize_impact,
)


@pytest.mark.unit
def test_spec_matrix_enterprise_critical_is_p1() -> None:
    assert calculate_priority("enterprise", "critical") == "P1"
    assert calculate_priority("individual", "low") == "P4"
    assert calculate_priority("department", "medium") == "P3"


@pytest.mark.unit
def test_example_payload_high_high_maps_to_p2() -> None:
    # Spec example uses impact/urgency high; high impact aliases to multiple_services.
    assert canonicalize_impact("high") == "multiple_services"
    assert calculate_priority("high", "high") == "P2"


@pytest.mark.unit
def test_unknown_impact_rejected() -> None:
    with pytest.raises(PriorityError):
        calculate_priority("planet", "high")
