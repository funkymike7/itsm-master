from __future__ import annotations

import pytest

from itsm_api.modules.changes.states import TransitionError, validate_transition


def _ok(current: str, target: str, **kwargs: object) -> None:
    validate_transition(
        current,
        target,
        change_type=str(kwargs.get("change_type", "normal")),
        change_model=kwargs.get("change_model"),  # type: ignore[arg-type]
        reason=kwargs.get("reason"),  # type: ignore[arg-type]
        review=kwargs.get("review"),  # type: ignore[arg-type]
    )


@pytest.mark.unit
def test_normal_happy_path_to_reviewed() -> None:
    _ok("draft", "assessed")
    _ok("assessed", "awaiting_approval")
    _ok("awaiting_approval", "authorized")
    _ok("authorized", "scheduled")
    _ok("scheduled", "implementing")
    _ok("implementing", "validating")
    _ok("validating", "completed")
    _ok("completed", "reviewed", review="services restored")


@pytest.mark.unit
def test_standard_may_preauthorize_with_model() -> None:
    _ok("assessed", "authorized", change_type="standard", change_model="std-restart")
    with pytest.raises(TransitionError):
        _ok("assessed", "authorized", change_type="standard", change_model=None)


@pytest.mark.unit
def test_emergency_cannot_skip_approval_even_with_model() -> None:
    with pytest.raises(TransitionError):
        _ok(
            "assessed",
            "authorized",
            change_type="emergency",
            change_model="emergency-cab",
        )
    with pytest.raises(TransitionError):
        _ok("assessed", "scheduled", change_type="emergency")


@pytest.mark.unit
def test_normal_cannot_skip_to_authorized() -> None:
    with pytest.raises(TransitionError):
        _ok("assessed", "authorized", change_type="normal")
    with pytest.raises(TransitionError):
        _ok("draft", "implementing", change_type="normal")
