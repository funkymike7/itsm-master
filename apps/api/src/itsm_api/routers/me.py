"""Caller identity from the verified access token."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from itsm_api.deps import CurrentUser, CurrentUserDep

router = APIRouter(tags=["identity"])


def _me_payload(user: CurrentUser) -> dict[str, Any]:
    return {
        "sub": user.sub,
        "email": user.email,
        "tenant_id": str(user.tenant_id),
        "roles": list(user.roles),
    }


@router.get("/me")
@router.get("/api/v1/me")
def get_me(request: Request, user: CurrentUserDep) -> dict[str, Any]:
    """Return the caller. Query and body tenant_id are ignored on purpose."""
    _ = request.query_params.get("tenant_id")
    return _me_payload(user)
