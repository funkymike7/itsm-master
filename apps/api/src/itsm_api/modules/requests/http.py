"""Shared HTTP helpers for catalog, request, and work-order routers."""

from __future__ import annotations

import base64
from typing import Any
from uuid import UUID

from fastapi import Request
from fastapi.responses import JSONResponse

from itsm_api.errors import problem_response

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def encode_cursor(record_id: UUID) -> str:
    return base64.urlsafe_b64encode(record_id.bytes).decode("ascii").rstrip("=")


def decode_cursor(raw: str) -> UUID | None:
    try:
        padded = raw + "=" * ((4 - len(raw) % 4) % 4)
        return UUID(bytes=base64.urlsafe_b64decode(padded.encode("ascii")))
    except (ValueError, TypeError):
        return None


def parse_page_size(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return DEFAULT_PAGE_SIZE
    try:
        value = int(raw)
    except ValueError:
        return None
    if value < 1 or value > MAX_PAGE_SIZE:
        return None
    return value


def correlation(request: Request) -> UUID | None:
    raw = request.headers.get("x-correlation-id")
    if not raw:
        return None
    try:
        return UUID(raw)
    except ValueError:
        return None


def error(request: Request, *, status: int, title: str, code: str, detail: str):
    return problem_response(
        status=status,
        title=title,
        code=code,
        detail=detail,
        instance=request.url.path,
        correlation_id=request.headers.get("x-correlation-id"),
    )


def parse_if_match(raw: str | None) -> int | None:
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    if value.startswith("W/"):
        value = value[2:].strip()
    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
    try:
        return int(value)
    except ValueError:
        return None


def as_response(payload: dict[str, Any], *, status_code: int) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=payload,
        headers={"ETag": f'"{payload["record_version"]}"'},
    )


def require_idempotency(request: Request) -> str | JSONResponse:
    key = request.headers.get("idempotency-key")
    if key is None or not (8 <= len(key) <= 128):
        return error(
            request,
            status=400,
            title="Bad Request",
            code="missing_idempotency_key",
            detail="Idempotency-Key header is required (8-128 characters)",
        )
    return key
