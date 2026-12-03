"""G8 bind mismatch reasons and canonical parameter digest."""

from __future__ import annotations

import pytest

from itsm_api.modules.approval.service import mismatch_reasons
from itsm_api.modules.approval.types import (
    REASON_ARTIFACT,
    REASON_PARAMETER,
    REASON_TARGET,
    canonical_parameter_digest,
)

pytestmark = pytest.mark.unit


def test_canonical_parameter_digest_is_stable() -> None:
    first = canonical_parameter_digest({"b": 1, "a": True})
    second = canonical_parameter_digest({"a": True, "b": 1})
    assert first == second
    assert len(first) == 64


def test_mismatch_reasons_detect_tamper() -> None:
    bound = {
        "artifact_sha256": "a" * 64,
        "parameter_digest": "b" * 64,
        "target_id": "ci-lab-workload",
        "environment": "lab",
        "policy_version": 1,
        "change_id": None,
    }
    reasons = mismatch_reasons(
        bound=bound,
        observed={
            "artifact_sha256": "c" * 64,
            "parameter_digest": "b" * 64,
            "target_id": "other-target",
            "environment": "lab",
            "policy_version": 1,
        },
    )
    codes = {item[0] for item in reasons}
    assert REASON_ARTIFACT in codes
    assert REASON_TARGET in codes
    assert REASON_PARAMETER not in codes
