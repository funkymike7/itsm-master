"""Loopback Prometheus text exposition. Low-cardinality labels only (D73, D82)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict

from fastapi import APIRouter, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import PlainTextResponse, Response
from starlette.types import ASGIApp

from itsm_api.errors import problem_response

BUCKETS = (0.005, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0)
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})
METRICS_PATHS = frozenset({"/metrics", "/api/v1/metrics"})

_lock = threading.Lock()
_requests: dict[tuple[str, str, str], int] = defaultdict(int)
_hist_counts: dict[tuple[str, str, str], list[int]] = {}
_hist_sum: dict[tuple[str, str, str], float] = defaultdict(float)
_hist_total: dict[tuple[str, str, str], int] = defaultdict(int)
_rate_limited = 0

router = APIRouter(tags=["platform"])


def reset_metrics() -> None:
    global _rate_limited
    with _lock:
        _requests.clear()
        _hist_counts.clear()
        _hist_sum.clear()
        _hist_total.clear()
        _rate_limited = 0


def inc_rate_limited() -> None:
    global _rate_limited
    with _lock:
        _rate_limited += 1


def is_loopback(request: Request) -> bool:
    client = request.client
    if client is None:
        return True
    host = (client.host or "").split("%", 1)[0]
    return host in LOOPBACK_HOSTS


def route_template(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if not path:
        return "unmatched"
    if path.startswith("/api/v1/"):
        return path[len("/api/v1") :]
    return path


def _status_class(code: int) -> str:
    return f"{code // 100}xx"


def _observe(method: str, template: str, status_class: str, seconds: float) -> None:
    key = (method, template, status_class)
    with _lock:
        _requests[key] += 1
        _hist_total[key] += 1
        _hist_sum[key] += seconds
        counts = _hist_counts.get(key)
        if counts is None:
            counts = [0] * len(BUCKETS)
            _hist_counts[key] = counts
        for index, bound in enumerate(BUCKETS):
            if seconds <= bound:
                counts[index] += 1


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def render_metrics() -> str:
    lines = [
        "# HELP itsm_http_requests_total HTTP requests",
        "# TYPE itsm_http_requests_total counter",
    ]
    with _lock:
        snapshot_requests = dict(_requests)
        snapshot_counts = {key: list(values) for key, values in _hist_counts.items()}
        snapshot_sum = dict(_hist_sum)
        snapshot_total = dict(_hist_total)
        rate_limited = _rate_limited
    for (method, template, status_class), count in sorted(snapshot_requests.items()):
        labels = (
            f'method="{_escape(method)}",route_template="{_escape(template)}",'
            f'status_class="{_escape(status_class)}"'
        )
        lines.append(f"itsm_http_requests_total{{{labels}}} {count}")
    lines.extend(
        [
            "# HELP itsm_http_request_duration_seconds HTTP request duration",
            "# TYPE itsm_http_request_duration_seconds histogram",
        ]
    )
    keys = sorted(set(snapshot_counts) | set(snapshot_total))
    for method, template, status_class in keys:
        labels = (
            f'method="{_escape(method)}",route_template="{_escape(template)}",'
            f'status_class="{_escape(status_class)}"'
        )
        counts = snapshot_counts.get((method, template, status_class), [0] * len(BUCKETS))
        running = 0
        for bound, bucket_count in zip(BUCKETS, counts, strict=True):
            running += bucket_count
            lines.append(
                f"itsm_http_request_duration_seconds_bucket{{{labels},le=\"{bound}\"}} {running}"
            )
        total = snapshot_total.get((method, template, status_class), running)
        lines.append(
            f"itsm_http_request_duration_seconds_bucket{{{labels},le=\"+Inf\"}} {total}"
        )
        lines.append(
            f"itsm_http_request_duration_seconds_sum{{{labels}}} "
            f"{snapshot_sum.get((method, template, status_class), 0.0)}"
        )
        lines.append(f"itsm_http_request_duration_seconds_count{{{labels}}} {total}")
    lines.extend(
        [
            "# HELP itsm_rate_limited_total Rate-limit rejections",
            "# TYPE itsm_rate_limited_total counter",
            f"itsm_rate_limited_total {rate_limited}",
        ]
    )
    return "\n".join(lines) + "\n"


class MetricsMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path.rstrip("/") or "/"
        if path in METRICS_PATHS:
            return await call_next(request)
        started = time.perf_counter()
        response = await call_next(request)
        seconds = time.perf_counter() - started
        _observe(
            request.method.upper(),
            route_template(request),
            _status_class(response.status_code),
            seconds,
        )
        return response


def _metrics_response(request: Request) -> Response:
    if not is_loopback(request):
        return problem_response(
            status=404,
            title="Not Found",
            code="not_found",
            detail="Metrics are loopback-only in this lab",
            instance=request.url.path,
        )
    return PlainTextResponse(
        render_metrics(), media_type="text/plain; version=0.0.4; charset=utf-8"
    )


@router.get("/metrics")
@router.get("/api/v1/metrics")
def get_metrics(request: Request) -> Response:
    return _metrics_response(request)
