"""In-process sliding-window rate limits keyed by tenant and subject (D74)."""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from itsm_api.deps import HTTPException, verify_access_token
from itsm_api.errors import correlation_id_from, problem_response
from itsm_api.metrics import inc_rate_limited

EXEMPT_PATHS = frozenset(
    {
        "/health",
        "/ready",
        "/metrics",
        "/api/v1/metrics",
        "/openapi.json",
        "/docs",
        "/redoc",
        "/events/webhook",
        "/api/v1/events/webhook",
    }
)
WINDOW_SECONDS = 60.0
DEFAULT_POST_LIMIT = 60
DEFAULT_GET_LIMIT = 300

_lock = threading.Lock()
_hits: dict[tuple[str, str, str], list[float]] = defaultdict(list)


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(1, value)


def post_limit() -> int:
    return _int_env("ITSM_RATE_LIMIT_POST", DEFAULT_POST_LIMIT)


def get_limit() -> int:
    return _int_env("ITSM_RATE_LIMIT_GET", DEFAULT_GET_LIMIT)


def reset_rate_limiter() -> None:
    with _lock:
        _hits.clear()


def _bucket(method: str) -> str:
    if method in {"POST", "PUT", "PATCH", "DELETE"}:
        return "POST"
    return "GET"


def allow(tenant_id: str, subject: str, method: str) -> tuple[bool, int]:
    """Return (allowed, retry_after_seconds)."""
    now = time.monotonic()
    key = (tenant_id, subject, _bucket(method))
    limit = post_limit() if key[2] == "POST" else get_limit()
    with _lock:
        stamps = [stamp for stamp in _hits[key] if now - stamp < WINDOW_SECONDS]
        if len(stamps) >= limit:
            _hits[key] = stamps
            oldest = stamps[0]
            retry = max(1, int(WINDOW_SECONDS - (now - oldest)) + 1)
            return False, retry
        stamps.append(now)
        _hits[key] = stamps
        return True, 0


def _exempt(request: Request) -> bool:
    if request.method == "OPTIONS":
        return True
    path = request.url.path.rstrip("/") or "/"
    if path in {"/health", "/ready"}:
        return True
    return path in EXEMPT_PATHS


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next) -> Response:
        if _exempt(request):
            return await call_next(request)
        authorization = request.headers.get("authorization")
        if authorization is None or not authorization.lower().startswith("bearer "):
            return await call_next(request)
        token = authorization.split(" ", 1)[1].strip()
        if not token:
            return await call_next(request)
        try:
            user = verify_access_token(token)
        except HTTPException:
            return await call_next(request)
        ok, retry_after = allow(str(user.tenant_id), user.sub, request.method)
        if ok:
            return await call_next(request)
        inc_rate_limited()
        return problem_response(
            status=429,
            title="Too Many Requests",
            code="rate_limited",
            detail="Rate limit exceeded for this tenant and subject",
            instance=request.url.path,
            correlation_id=correlation_id_from(request),
            headers={"Retry-After": str(retry_after)},
        )
