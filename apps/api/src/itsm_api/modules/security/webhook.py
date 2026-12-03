"""HMAC-SHA256 webhook ingest. Tenant is part of the signed material."""

from __future__ import annotations

import hmac
import os
from hashlib import sha256
from uuid import UUID

SKEW_SECONDS = 300
SIGNATURE_HEADER = "x-itsm-signature"
TIMESTAMP_HEADER = "x-itsm-timestamp"
NONCE_HEADER = "x-itsm-nonce"
TENANT_HEADER = "x-itsm-tenant-id"


class WebhookAuthError(Exception):
    def __init__(self, status: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail


def hmac_secret() -> str:
    return os.environ.get("ITSM_EVENT_HMAC_SECRET", "").strip()


def signed_message(timestamp: str, nonce: str, tenant_id: str, body: bytes) -> bytes:
    return f"{timestamp}.{nonce}.{tenant_id}.".encode() + body


def signature_hex(secret: str, timestamp: str, nonce: str, tenant_id: str, body: bytes) -> str:
    digest = hmac.new(
        secret.encode("utf-8"),
        signed_message(timestamp, nonce, tenant_id, body),
        sha256,
    )
    return digest.hexdigest()


def verify_webhook(
    *,
    secret: str,
    timestamp: str,
    nonce: str,
    tenant_id: str,
    body: bytes,
    signature: str,
    now: float,
) -> UUID:
    if not secret:
        raise WebhookAuthError(
            503,
            "webhook_secret_missing",
            "ITSM_EVENT_HMAC_SECRET is not configured",
        )
    if not timestamp or not nonce or not tenant_id or not signature:
        raise WebhookAuthError(401, "unauthorized", "Webhook HMAC headers are required")
    if len(nonce) < 8 or len(nonce) > 128:
        raise WebhookAuthError(400, "invalid_request", "X-ITSM-Nonce must be 8-128 characters")
    try:
        ts = int(timestamp)
    except ValueError as exc:
        raise WebhookAuthError(
            400, "invalid_request", "X-ITSM-Timestamp must be unix seconds"
        ) from exc
    if abs(now - ts) > SKEW_SECONDS:
        raise WebhookAuthError(
            400, "invalid_request", "Webhook timestamp is outside the 5 minute window"
        )
    try:
        tid = UUID(tenant_id)
    except ValueError as exc:
        raise WebhookAuthError(401, "unauthorized", "X-ITSM-Tenant-Id must be a UUID") from exc
    expected = signature_hex(secret, timestamp, nonce, str(tid), body)
    provided = signature.strip().lower().removeprefix("sha256=")
    if len(provided) != len(expected) or not hmac.compare_digest(expected, provided):
        raise WebhookAuthError(401, "unauthorized", "Webhook signature is invalid")
    return tid
