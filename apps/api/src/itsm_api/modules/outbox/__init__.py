"""Transactional outbox. Tenant id is copied from the row, never from the payload alone."""

from itsm_api.modules.outbox.service import enqueue, enqueue_heartbeat

__all__ = ["enqueue", "enqueue_heartbeat"]
