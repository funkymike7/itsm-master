from __future__ import annotations

import pytest

from itsm_api.modules.incidents.states import TransitionError, validate_transition


@pytest.mark.unit
def test_happy_path_to_closed() -> None:
    validate_transition("new", "classified", reason=None)
    validate_transition("classified", "assigned", reason=None)
    validate_transition("assigned", "investigating", reason=None)
    validate_transition("investigating", "resolution_proposed", reason=None)
    validate_transition("resolution_proposed", "resolution_in_progress", reason=None)
    validate_transition("resolution_in_progress", "resolved", reason="restored in lab")
    validate_transition("resolved", "closed", reason=None)


@pytest.mark.unit
def test_cannot_skip_to_closed() -> None:
    with pytest.raises(TransitionError):
        validate_transition("new", "closed", reason="done")


@pytest.mark.unit
def test_resolve_requires_reason() -> None:
    with pytest.raises(TransitionError):
        validate_transition("resolution_in_progress", "resolved", reason=None)
    with pytest.raises(TransitionError):
        validate_transition("resolution_in_progress", "resolved", reason="  ")


@pytest.mark.unit
def test_reopen_requires_reason() -> None:
    with pytest.raises(TransitionError):
        validate_transition("resolved", "investigating", reason=None)
    validate_transition("resolved", "investigating", reason="recurrence")


@pytest.mark.unit
def test_cancelled_is_terminal() -> None:
    with pytest.raises(TransitionError):
        validate_transition("cancelled", "investigating", reason="undo")
