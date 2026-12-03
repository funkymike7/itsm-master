"""Knowledge article and hybrid search HTTP API. Tenant from the token."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Header, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.knowledge.drafts import (
    edit_article,
    find_solution_idempotency,
    generate_from_investigation,
    get_solution,
    list_solutions,
    review_solution,
    transition_article,
)
from itsm_api.modules.knowledge.service import (
    create_article,
    find_idempotency,
    get_article,
    list_articles,
    search_articles,
)
from itsm_api.modules.knowledge.types import (
    KnowledgeCitationError,
    KnowledgeTransitionError,
    KnowledgeValidationError,
)
from itsm_api.modules.outbox.service import OutboxWriteError
from itsm_api.modules.requests.http import (
    MAX_PAGE_SIZE,
    as_response,
    correlation,
    decode_cursor,
    encode_cursor,
    error,
    parse_if_match,
    parse_page_size,
    require_idempotency,
)
from itsm_api.tenancy import set_tenant_guc

router = APIRouter(tags=["knowledge"])


def _page(
    request: Request,
    page_cursor: str | None,
    page_size: str | None,
) -> tuple[int, UUID | None] | Any:
    size = parse_page_size(page_size)
    if size is None:
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_page_size",
            detail=f"page[size] must be an integer from 1 to {MAX_PAGE_SIZE}",
        )
    after = decode_cursor(page_cursor) if page_cursor else None
    if page_cursor and after is None:
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_page_cursor",
            detail="page[cursor] is not a valid cursor",
        )
    return size, after


def _write_error(request: Request, exc: Exception) -> Any:
    if isinstance(exc, KnowledgeCitationError):
        return error(
            request,
            status=422,
            title="Unprocessable Entity",
            code="citation_untrusted",
            detail=str(exc),
        )
    if isinstance(exc, KnowledgeTransitionError):
        status = 412 if "record_version" in str(exc) else 409
        code = "precondition_failed" if status == 412 else "invalid_transition"
        return error(
            request,
            status=status,
            title="Conflict" if status == 409 else "Precondition Failed",
            code=code,
            detail=str(exc),
        )
    if isinstance(exc, KnowledgeValidationError):
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    if isinstance(exc, (AuditWriteError, OutboxWriteError)):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    if isinstance(exc, IntegrityError):
        return error(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Idempotency key or display_id is already bound",
        )
    raise exc


@router.post("/knowledge/articles")
@router.post("/api/v1/knowledge/articles")
def post_articles(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    key = require_idempotency(request)
    if not isinstance(key, str):
        return key
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            prior = find_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                created = prior
                replay = True
            else:
                created = create_article(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    body=payload,
                    idempotency_key=key,
                    correlation_id=correlation(request),
                )
                replay = False
    except (KnowledgeValidationError, AuditWriteError, OutboxWriteError, IntegrityError) as exc:
        return _write_error(request, exc)
    return as_response(created, status_code=200 if replay else 201)


@router.get("/knowledge/articles")
@router.get("/api/v1/knowledge/articles")
def get_articles(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
) -> Any:
    parsed = _page(request, page_cursor, page_size)
    if not isinstance(parsed, tuple):
        return parsed
    size, after = parsed
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_articles(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(UUID(page[-1]["id"]))
    return {"data": page, "next_cursor": next_cursor}


@router.get("/knowledge/articles/{article_id}")
@router.get("/api/v1/knowledge/articles/{article_id}")
def get_one_article(request: Request, user: CurrentUserDep, article_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_article(conn, user.tenant_id, article_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Article not found",
        )
    return as_response(payload, status_code=200)


@router.post("/knowledge/search")
@router.post("/api/v1/knowledge/search")
def post_search(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    query = str(payload.get("query") or "")
    raw_codes = payload.get("error_codes") or []
    if isinstance(raw_codes, str):
        codes = [part.strip() for part in raw_codes.split(",") if part.strip()]
    elif isinstance(raw_codes, list):
        codes = [str(item).strip() for item in raw_codes if str(item).strip()]
    else:
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail="error_codes must be an array of strings",
        )
    platform = str(payload["platform"]).strip() if payload.get("platform") else None
    version = str(payload["version"]).strip() if payload.get("version") else None
    engine = get_engine()
    try:
        with engine.connect() as conn:
            set_tenant_guc(conn, user.tenant_id)
            hits = search_articles(
                conn,
                user.tenant_id,
                query=query,
                error_codes=codes,
                platform=platform,
                version=version,
            )
    except KnowledgeValidationError as exc:
        return _write_error(request, exc)
    return {"data": hits}


@router.post("/knowledge/drafts")
@router.post("/api/v1/knowledge/drafts")
@router.post("/solutions")
@router.post("/api/v1/solutions")
def post_solutions(
    request: Request,
    user: CurrentUserDep,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    key = require_idempotency(request)
    if not isinstance(key, str):
        return key
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            prior = find_solution_idempotency(conn, user.tenant_id, key)
            if prior is not None:
                created = prior
                replay = True
            else:
                created = generate_from_investigation(
                    conn,
                    tenant_id=user.tenant_id,
                    actor=user.sub,
                    body=payload,
                    idempotency_key=key,
                    correlation_id=correlation(request),
                )
                replay = False
    except LookupError:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Investigation not found",
        )
    except (
        KnowledgeCitationError,
        KnowledgeTransitionError,
        KnowledgeValidationError,
        AuditWriteError,
        OutboxWriteError,
        IntegrityError,
    ) as exc:
        return _write_error(request, exc)
    status = 200 if replay else 201
    if request.url.path.endswith("/drafts"):
        engine = get_engine()
        with engine.connect() as conn:
            set_tenant_guc(conn, user.tenant_id)
            article = get_article(conn, user.tenant_id, UUID(created["article_id"]))
        if article is None:
            return error(
                request,
                status=404,
                title="Not Found",
                code="not_found",
                detail="Article not found",
            )
        article["solution_id"] = created["id"]
        article["recommended"] = created["recommended"]
        article["uncertainty"] = created["uncertainty"]
        article["citations"] = created["citations"]
        return as_response(article, status_code=status)
    return as_response(created, status_code=status)


@router.get("/solutions")
@router.get("/api/v1/solutions")
def get_solutions(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
) -> Any:
    parsed = _page(request, page_cursor, page_size)
    if not isinstance(parsed, tuple):
        return parsed
    size, after = parsed
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_solutions(conn, user.tenant_id, after=after, limit=size + 1)
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(UUID(page[-1]["id"]))
    return {"data": page, "next_cursor": next_cursor}


@router.get("/solutions/{solution_id}")
@router.get("/api/v1/solutions/{solution_id}")
def get_one_solution(request: Request, user: CurrentUserDep, solution_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_solution(conn, user.tenant_id, solution_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Solution not found",
        )
    return as_response(payload, status_code=200)


@router.post("/solutions/{solution_id}/reviews")
@router.post("/api/v1/solutions/{solution_id}/reviews")
def post_solution_review(
    request: Request,
    user: CurrentUserDep,
    solution_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = review_solution(
                conn,
                tenant_id=user.tenant_id,
                solution_id=solution_id,
                actor=user.sub,
                body=payload,
                correlation_id=correlation(request),
            )
    except LookupError:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Solution not found",
        )
    except (
        KnowledgeCitationError,
        KnowledgeTransitionError,
        KnowledgeValidationError,
        AuditWriteError,
        OutboxWriteError,
        IntegrityError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(updated, status_code=200)


@router.post("/knowledge/articles/{article_id}/transitions")
@router.post("/api/v1/knowledge/articles/{article_id}/transitions")
def post_article_transition(
    request: Request,
    user: CurrentUserDep,
    article_id: UUID,
    body: Annotated[dict[str, Any], Body()],
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    target = payload.get("to") or payload.get("lifecycle") or payload.get("state")
    if not isinstance(target, str) or not target.strip():
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail="to is required",
        )
    reason = payload.get("reason")
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = transition_article(
                conn,
                tenant_id=user.tenant_id,
                article_id=article_id,
                actor=user.sub,
                target=target.strip(),
                reason=str(reason) if reason is not None else None,
                correlation_id=correlation(request),
            )
    except LookupError:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Article not found",
        )
    except (
        KnowledgeTransitionError,
        KnowledgeValidationError,
        AuditWriteError,
        OutboxWriteError,
        IntegrityError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(updated, status_code=200)


@router.patch("/knowledge/articles/{article_id}")
@router.patch("/api/v1/knowledge/articles/{article_id}")
def patch_article(
    request: Request,
    user: CurrentUserDep,
    article_id: UUID,
    body: Annotated[dict[str, Any], Body()],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    payload.pop("lifecycle", None)
    payload.pop("state", None)
    version = parse_if_match(if_match)
    if version is None:
        return error(
            request,
            status=428,
            title="Precondition Required",
            code="if_match_required",
            detail="If-Match with the current ETag is required for PATCH",
        )
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = edit_article(
                conn,
                tenant_id=user.tenant_id,
                article_id=article_id,
                actor=user.sub,
                body=payload,
                expected_version=version,
                correlation_id=correlation(request),
            )
    except LookupError:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Article not found",
        )
    except (
        KnowledgeTransitionError,
        KnowledgeValidationError,
        AuditWriteError,
        OutboxWriteError,
        IntegrityError,
    ) as exc:
        return _write_error(request, exc)
    return as_response(updated, status_code=200)
