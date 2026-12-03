from __future__ import annotations

import pytest

from itsm_api.modules.requests.states import (
    TransitionError,
    validate_request_transition,
    validate_work_order_transition,
)


@pytest.mark.unit
def test_request_happy_path_without_approval() -> None:
    validate_request_transition(
        "submitted", "fulfilling", requires_approval=False, reason=None
    )
    validate_request_transition(
        "fulfilling", "fulfilled", requires_approval=False, reason=None
    )


@pytest.mark.unit
def test_request_requires_approval_before_fulfillment() -> None:
    with pytest.raises(TransitionError):
        validate_request_transition(
            "submitted", "fulfilling", requires_approval=True, reason=None
        )
    validate_request_transition(
        "submitted", "awaiting_approval", requires_approval=True, reason=None
    )
    validate_request_transition(
        "awaiting_approval", "fulfilling", requires_approval=True, reason=None
    )


@pytest.mark.unit
def test_work_order_dependency_blocks_start() -> None:
    with pytest.raises(TransitionError):
        validate_work_order_transition(
            "assigned", "in_progress", reason=None, dependency_complete=False
        )
    validate_work_order_transition(
        "assigned", "in_progress", reason=None, dependency_complete=True
    )


@pytest.mark.unit
def test_work_order_blocked_requires_reason() -> None:
    with pytest.raises(TransitionError):
        validate_work_order_transition(
            "in_progress", "blocked", reason=None, dependency_complete=True
        )
