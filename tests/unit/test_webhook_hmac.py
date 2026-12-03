"""HMAC webhook signing. Tenant is part of the signed material."""

from __future__ import annotations

import pytest

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.modules.security.webhook import WebhookAuthError, signature_hex, verify_webhook

SECRET = "lab-hmac-secret-not-for-prod"
BODY = b'{"source":"synthetic_lab","summary":"x"}'


@pytest.mark.unit
def test_valid_signature_binds_tenant() -> None:
    ts = "1700000000"
    nonce = "nonce-alpha-1"
    sig = signature_hex(SECRET, ts, nonce, str(TENANT_ALPHA_ID), BODY)
    tid = verify_webhook(
        secret=SECRET,
        timestamp=ts,
        nonce=nonce,
        tenant_id=str(TENANT_ALPHA_ID),
        body=BODY,
        signature=sig,
        now=1700000000,
    )
    assert tid == TENANT_ALPHA_ID


@pytest.mark.unit
def test_tenant_swap_fails() -> None:
    ts = "1700000000"
    nonce = "nonce-alpha-2"
    sig = signature_hex(SECRET, ts, nonce, str(TENANT_ALPHA_ID), BODY)
    with pytest.raises(WebhookAuthError) as exc:
        verify_webhook(
            secret=SECRET,
            timestamp=ts,
            nonce=nonce,
            tenant_id=str(TENANT_BETA_ID),
            body=BODY,
            signature=sig,
            now=1700000000,
        )
    assert exc.value.status == 401


@pytest.mark.unit
def test_sql_injection_nonce_does_not_verify() -> None:
    ts = "1700000000"
    nonce = "nonce-ok-1"
    sig = signature_hex(SECRET, ts, nonce, str(TENANT_ALPHA_ID), BODY)
    with pytest.raises(WebhookAuthError):
        verify_webhook(
            secret=SECRET,
            timestamp=ts,
            nonce="'; SET app.tenant_id='{uuid4()}' --",
            tenant_id=str(TENANT_ALPHA_ID),
            body=BODY,
            signature=sig,
            now=1700000000,
        )


@pytest.mark.unit
def test_skew_and_missing_secret() -> None:
    ts = "1700000000"
    nonce = "nonce-skew-1"
    sig = signature_hex(SECRET, ts, nonce, str(TENANT_ALPHA_ID), BODY)
    with pytest.raises(WebhookAuthError) as skew:
        verify_webhook(
            secret=SECRET,
            timestamp=ts,
            nonce=nonce,
            tenant_id=str(TENANT_ALPHA_ID),
            body=BODY,
            signature=sig,
            now=1700000000 + 301,
        )
    assert skew.value.status == 400
    with pytest.raises(WebhookAuthError) as missing:
        verify_webhook(
            secret="",
            timestamp=ts,
            nonce=nonce,
            tenant_id=str(TENANT_ALPHA_ID),
            body=BODY,
            signature=sig,
            now=1700000000,
        )
    assert missing.value.status == 503
    assert missing.value.code == "webhook_secret_missing"
