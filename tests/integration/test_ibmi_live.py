"""Live IBM i XMLSERVICE reads. Skip without authorized access.

This module is not IBM i compatibility certification. Live-read belongs
to a later task. Unset ITSM_LIVE_IBMI skips with ibm_i_access_unavailable.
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


def test_live_xmlservice_is_not_shipped_in_this_slice() -> None:
    pytest.skip("ibm_i_live_read_deferred_to_CON-002")
