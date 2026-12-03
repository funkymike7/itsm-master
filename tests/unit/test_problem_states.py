from __future__ import annotations

import pytest

from itsm_api.modules.problems.states import TransitionError, validate_transition


@pytest.mark.unit
def test_happy_path_to_closed() -> None:
    validate_transition("identified", "assessing", reason=None, confirmed_cause=None)
    validate_transition("assessing", "investigating", reason=None, confirmed_cause=None)
    validate_transition(
        "investigating", "known_error", reason=None, confirmed_cause="cardinality"
    )
    validate_transition(
        "known_error", "corrective_action_planned", reason=None, confirmed_cause=None
    )
    validate_transition(
        "corrective_action_planned", "resolved", reason=None, confirmed_cause=None
    )
    validate_transition("resolved", "closed", reason=None, confirmed_cause=None)


@pytest.mark.unit
def test_cannot_skip_to_closed() -> None:
    with pytest.raises(TransitionError):
        validate_transition("identified", "closed", reason="done", confirmed_cause=None)


@pytest.mark.unit
def test_known_error_requires_confirmed_cause() -> None:
    with pytest.raises(TransitionError):
        validate_transition("investigating", "known_error", reason=None, confirmed_cause=None)
    validate_transition(
        "investigating", "known_error", reason=None, confirmed_cause="retention too high"
    )


@pytest.mark.unit
def test_reopen_requires_reason() -> None:
    with pytest.raises(TransitionError):
        validate_transition("resolved", "investigating", reason=None, confirmed_cause=None)
    validate_transition(
        "resolved", "investigating", reason="recurrence", confirmed_cause=None
    )
