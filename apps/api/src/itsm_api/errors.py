"""RFC 9457 application/problem+json responses."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_JSON = "application/problem+json"
PROBLEM_TYPE_BASE = "https://itsm.local/problems"

STATUS_DEFAULTS: dict[int, tuple[str, str]] = {
    401: ("Unauthorized", "unauthorized"),
    403: ("Forbidden", "forbidden"),
    404: ("Not Found", "not_found"),
}

def _contract_path() -> Path:
    here = Path(__file__).resolve()
    candidates = [
        Path("/app/packages/api-contracts/openapi.yaml"),
        Path.cwd() / "packages" / "api-contracts" / "openapi.yaml",
    ]
    for parent in (here.parent, *here.parents):
        candidates.append(parent / "packages" / "api-contracts" / "openapi.yaml")
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("packages/api-contracts/openapi.yaml is not on disk")


def correlation_id_from(request: Request) -> str:
    raw = request.headers.get("x-correlation-id") or request.headers.get("x-request-id")
    if raw:
        return raw
    return str(uuid4())


def problem_type(code: str) -> str:
    return f"{PROBLEM_TYPE_BASE}/{code.replace('_', '-')}"


def problem_body(
    *,
    status: int,
    title: str,
    code: str,
    detail: str | None = None,
    instance: str | None = None,
    correlation_id: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": problem_type(code),
        "title": title,
        "status": status,
        "code": code,
        "correlation_id": correlation_id or str(uuid4()),
    }
    if detail is not None:
        body["detail"] = detail
    if instance is not None:
        body["instance"] = instance
    return body


def problem_response(
    *,
    status: int,
    title: str,
    code: str,
    detail: str | None = None,
    instance: str | None = None,
    correlation_id: str | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=problem_body(
            status=status,
            title=title,
            code=code,
            detail=detail,
            instance=instance,
            correlation_id=correlation_id,
        ),
        media_type=PROBLEM_JSON,
        headers=headers,
    )


def load_openapi() -> dict[str, Any]:
    payload = yaml.safe_load(_contract_path().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("OpenAPI contract must be a mapping")
    return payload


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code not in STATUS_DEFAULTS:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
                headers=exc.headers,
            )
        title, code = STATUS_DEFAULTS[exc.status_code]
        detail = exc.detail if isinstance(exc.detail, str) else title
        return problem_response(
            status=exc.status_code,
            title=title,
            code=code,
            detail=detail,
            instance=request.url.path,
            correlation_id=correlation_id_from(request),
            headers=dict(exc.headers) if exc.headers else None,
        )


def attach_openapi(app: FastAPI) -> None:
    def custom_openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            app.openapi_schema = copy.deepcopy(load_openapi())
        return app.openapi_schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
