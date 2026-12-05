"""Lab feature flag for Operational Intelligence. Default on; 0 rolls back writes."""

from __future__ import annotations

import os

from itsm_api.modules.intelligence.common import IntelligenceValidationError

OI_ENABLED_ENV = "ITSM_OI_ENABLED"
_DISABLED = frozenset({"0", "false", "off", "no", "disabled"})
_ENABLED = frozenset({"", "1", "true", "on", "yes", "enabled"})


def oi_enabled() -> bool:
    """Unset/empty means enabled so existing lab ingest and OI writes keep working."""
    raw = os.environ.get(OI_ENABLED_ENV, "").strip().lower()
    if raw in _DISABLED:
        return False
    if raw in _ENABLED:
        return True
    return True


def require_oi_enabled() -> None:
    if not oi_enabled():
        raise IntelligenceValidationError(
            "Operational Intelligence is disabled by ITSM_OI_ENABLED",
            code="oi_disabled",
        )
