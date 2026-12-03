"""CMDB and service HTTP API. Tenant comes from the token."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Header, Query, Request
from sqlalchemy.exc import IntegrityError

from itsm_api.db import get_engine
from itsm_api.deps import CurrentUserDep
from itsm_api.modules.audit.service import AuditWriteError
from itsm_api.modules.cmdb.service import (
    create_item,
    create_relationship,
    end_relationship,
    find_item_idempotency,
    find_relationship_idempotency,
    get_item,
    get_relationship,
    impact_graph,
    item_payload,
    list_items,
    list_relationships,
    relationship_payload,
    service_health,
    update_item,
)
from itsm_api.modules.cmdb.types import (
    SERVICE_CLASSES,
    CmdbValidationError,
    CycleError,
    DuplicateIdentityError,
    VersionConflict,
    clamp_depth,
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

router = APIRouter(tags=["cmdb"])
services_router = APIRouter(tags=["services"])


@router.post("/cmdb/items")
@router.post("/api/v1/cmdb/items")
def post_items(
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
            prior = find_item_idempotency(conn, user.tenant_id, key)
            created = create_item(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
            replay = prior is not None
    except CmdbValidationError as exc:
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except DuplicateIdentityError as exc:
        return error(request, status=409, title="Conflict", code="conflict", detail=str(exc))
    except (AuditWriteError, OutboxWriteError):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    except IntegrityError:
        return error(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Idempotency key is already bound",
        )
    return as_response(created, status_code=200 if replay else 201)


@router.get("/cmdb/items")
@router.get("/api/v1/cmdb/items")
def get_items(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
    ci_class: Annotated[str | None, Query()] = None,
) -> Any:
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
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_items(
            conn, user.tenant_id, after=after, limit=size + 1, ci_class=ci_class
        )
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [item_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/cmdb/items/{item_id}")
@router.get("/api/v1/cmdb/items/{item_id}")
def get_one_item(request: Request, user: CurrentUserDep, item_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_item(conn, user.tenant_id, item_id)
    if payload is None:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Item not found"
        )
    return as_response(payload, status_code=200)


@router.patch("/cmdb/items/{item_id}")
@router.patch("/api/v1/cmdb/items/{item_id}")
def patch_item(
    request: Request,
    user: CurrentUserDep,
    item_id: UUID,
    body: Annotated[dict[str, Any], Body()],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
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
            updated = update_item(
                conn,
                tenant_id=user.tenant_id,
                item_id=item_id,
                actor=user.sub,
                body=payload,
                expected_version=version,
                correlation_id=correlation(request),
            )
    except LookupError:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Item not found"
        )
    except VersionConflict:
        return error(
            request,
            status=412,
            title="Precondition Failed",
            code="precondition_failed",
            detail="If-Match does not match the current record_version",
        )
    except CmdbValidationError as exc:
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except DuplicateIdentityError as exc:
        return error(request, status=409, title="Conflict", code="conflict", detail=str(exc))
    except (AuditWriteError, OutboxWriteError):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return as_response(updated, status_code=200)


@router.delete("/cmdb/items/{item_id}")
@router.delete("/api/v1/cmdb/items/{item_id}")
def delete_item(request: Request, item_id: UUID) -> Any:
    _ = item_id
    return error(
        request,
        status=405,
        title="Method Not Allowed",
        code="method_not_allowed",
        detail="CIs are flagged stale with PATCH; they are not deleted",
    )


@router.get("/cmdb/items/{item_id}/impact")
@router.get("/api/v1/cmdb/items/{item_id}/impact")
def get_item_impact(
    request: Request,
    user: CurrentUserDep,
    item_id: UUID,
    max_depth: Annotated[int | None, Query()] = None,
) -> Any:
    engine = get_engine()
    try:
        with engine.connect() as conn:
            set_tenant_guc(conn, user.tenant_id)
            return impact_graph(
                conn, user.tenant_id, item_id, max_depth=clamp_depth(max_depth)
            )
    except LookupError:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Item not found"
        )


@router.post("/cmdb/relationships")
@router.post("/api/v1/cmdb/relationships")
def post_relationships(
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
            prior = find_relationship_idempotency(conn, user.tenant_id, key)
            created = create_relationship(
                conn,
                tenant_id=user.tenant_id,
                actor=user.sub,
                body=payload,
                idempotency_key=key,
                correlation_id=correlation(request),
            )
            replay = prior is not None
    except CmdbValidationError as exc:
        return error(
            request, status=400, title="Bad Request", code="invalid_request", detail=str(exc)
        )
    except CycleError as exc:
        return error(
            request, status=409, title="Conflict", code="cycle_detected", detail=str(exc)
        )
    except DuplicateIdentityError as exc:
        return error(request, status=409, title="Conflict", code="conflict", detail=str(exc))
    except LookupError:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Item not found"
        )
    except (AuditWriteError, OutboxWriteError):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    except IntegrityError:
        return error(
            request,
            status=409,
            title="Conflict",
            code="conflict",
            detail="Idempotency key is already bound",
        )
    return as_response(created, status_code=200 if replay else 201)


@router.get("/cmdb/relationships")
@router.get("/api/v1/cmdb/relationships")
def get_relationships(
    request: Request,
    user: CurrentUserDep,
    page_cursor: str | None = Query(None, alias="page[cursor]"),
    page_size: str | None = Query(None, alias="page[size]"),
    from_item_id: Annotated[UUID | None, Query()] = None,
) -> Any:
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
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        rows = list_relationships(
            conn,
            user.tenant_id,
            after=after,
            limit=size + 1,
            from_item_id=from_item_id,
        )
    next_cursor = None
    page = rows
    if len(rows) > size:
        page = rows[:size]
        next_cursor = encode_cursor(page[-1].id)
    return {"data": [relationship_payload(row) for row in page], "next_cursor": next_cursor}


@router.get("/cmdb/relationships/{relationship_id}")
@router.get("/api/v1/cmdb/relationships/{relationship_id}")
def get_one_relationship(
    request: Request, user: CurrentUserDep, relationship_id: UUID
) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        payload = get_relationship(conn, user.tenant_id, relationship_id)
    if payload is None:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Relationship not found",
        )
    return as_response(payload, status_code=200)


@router.patch("/cmdb/relationships/{relationship_id}")
@router.patch("/api/v1/cmdb/relationships/{relationship_id}")
def patch_relationship(
    request: Request,
    user: CurrentUserDep,
    relationship_id: UUID,
    body: Annotated[dict[str, Any], Body()],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Any:
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    version = parse_if_match(if_match)
    if version is None:
        return error(
            request,
            status=428,
            title="Precondition Required",
            code="if_match_required",
            detail="If-Match with the current ETag is required for PATCH",
        )
    if not payload.get("ended") and payload.get("ended_at") is None:
        return error(
            request,
            status=400,
            title="Bad Request",
            code="invalid_request",
            detail="ended=true is required to close a relationship",
        )
    engine = get_engine()
    try:
        with engine.begin() as conn:
            set_tenant_guc(conn, user.tenant_id)
            updated = end_relationship(
                conn,
                tenant_id=user.tenant_id,
                relationship_id=relationship_id,
                actor=user.sub,
                expected_version=version,
                correlation_id=correlation(request),
            )
    except LookupError:
        return error(
            request,
            status=404,
            title="Not Found",
            code="not_found",
            detail="Relationship not found",
        )
    except VersionConflict:
        return error(
            request,
            status=412,
            title="Precondition Failed",
            code="precondition_failed",
            detail="If-Match does not match the current record_version",
        )
    except (AuditWriteError, OutboxWriteError):
        return error(
            request,
            status=500,
            title="Audit failed",
            code="audit_failed",
            detail="The write was rolled back because the audit insert failed.",
        )
    return as_response(updated, status_code=200)


@services_router.get("/services/{service_id}")
@services_router.get("/api/v1/services/{service_id}")
def get_service(request: Request, user: CurrentUserDep, service_id: UUID) -> Any:
    engine = get_engine()
    with engine.connect() as conn:
        set_tenant_guc(conn, user.tenant_id)
        item = get_item(conn, user.tenant_id, service_id)
    if item is None or item["ci_class"] not in SERVICE_CLASSES:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Service not found"
        )
    return as_response(item, status_code=200)


@services_router.get("/services/{service_id}/health")
@services_router.get("/api/v1/services/{service_id}/health")
def get_service_health(request: Request, user: CurrentUserDep, service_id: UUID) -> Any:
    engine = get_engine()
    try:
        with engine.connect() as conn:
            set_tenant_guc(conn, user.tenant_id)
            return service_health(conn, user.tenant_id, service_id)
    except LookupError:
        return error(
            request, status=404, title="Not Found", code="not_found", detail="Service not found"
        )
