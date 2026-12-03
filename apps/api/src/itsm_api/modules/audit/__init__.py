"""Append-only audit. Writes fail closed with the originating transaction."""

from itsm_api.modules.audit.service import (
    AuditWriteError,
    record_event,
    upsert_setting_with_audit,
)

__all__ = ["AuditWriteError", "record_event", "upsert_setting_with_audit"]
