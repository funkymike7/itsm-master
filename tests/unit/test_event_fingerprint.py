from __future__ import annotations

import pytest

from itsm_api.modules.events.types import fingerprint, payload_digest


@pytest.mark.unit
def test_fingerprint_is_stable_for_same_identity() -> None:
    kwargs = {
        "source": "synthetic_lab",
        "external_id": "alert-1",
        "event_class": "alert",
        "resource": {"identity": "ci-lab-workload"},
    }
    first = fingerprint(**kwargs)
    second = fingerprint(**kwargs)
    assert first == second
    assert len(first) == 64


@pytest.mark.unit
def test_fingerprint_changes_with_resource() -> None:
    base = {
        "source": "synthetic_lab",
        "external_id": "alert-1",
        "event_class": "alert",
        "resource": {"identity": "ci-lab-workload"},
    }
    other = {**base, "resource": {"identity": "ci-other"}}
    assert fingerprint(**base) != fingerprint(**other)


@pytest.mark.unit
def test_payload_digest_canonicalizes_key_order() -> None:
    assert payload_digest({"b": 1, "a": 2}) == payload_digest({"a": 2, "b": 1})
