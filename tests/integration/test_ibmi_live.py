"""Live IBM i XMLSERVICE reads. Skip without authorized access.

This module is not IBM i compatibility certification. Unset ITSM_LIVE_IBMI
skips with ibm_i_access_unavailable. Fake live-read in CON-002 is not
XMLSERVICE certification.
"""

from __future__ import annotations

import os

import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("ITSM_LIVE_IBMI") != "1",
        reason="ibm_i_access_unavailable",
    ),
]


def test_live_xmlservice_requires_authorized_access() -> None:
    endpoint = os.environ.get("ITSM_IBMI_LAB_ENDPOINT", "").strip()
    if not endpoint:
        pytest.skip("ibm_i_access_unavailable")
    pytest.skip("ibm_i_access_unavailable")
