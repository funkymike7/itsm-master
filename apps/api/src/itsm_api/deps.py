"""Authenticated context. Tenant comes from a verified access token, never the body."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Annotated, Any
from uuid import UUID

import httpx
import jwt
from fastapi import Depends, Header, HTTPException
from jwt import InvalidTokenError, PyJWK

ALLOWED_ALGS = ("RS256",)


@dataclass(frozen=True)
class CurrentUser:
    sub: str
    tenant_id: UUID
    email: str | None
    roles: tuple[str, ...]


def _unauthorized(detail: str = "Invalid or missing access token") -> HTTPException:
    return HTTPException(
        status_code=401,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def oidc_issuer() -> str:
    return os.environ.get("OIDC_ISSUER", "").rstrip("/")


def oidc_audience() -> str:
    return os.environ.get("OIDC_AUDIENCE", "itsm-api")


def oidc_jwks_url() -> str:
    return os.environ.get("OIDC_JWKS_URL", "")


def fetch_jwks() -> dict[str, Any]:
    url = oidc_jwks_url()
    if not url:
        raise HTTPException(status_code=503, detail="OIDC JWKS URL is not configured")
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get(url)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="OIDC JWKS is unavailable") from exc
    if not isinstance(payload, dict) or "keys" not in payload:
        raise HTTPException(status_code=503, detail="OIDC JWKS is unavailable")
    return payload


def _header_alg(token: str) -> str:
    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise _unauthorized() from exc
    alg = header.get("alg")
    if not isinstance(alg, str) or alg.lower() == "none" or alg not in ALLOWED_ALGS:
        raise _unauthorized("JWT algorithm is not allowed")
    return alg


def _signing_key(token: str) -> Any:
    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise _unauthorized() from exc
    kid = header.get("kid")
    jwks = fetch_jwks()
    for jwk in jwks.get("keys", []):
        if kid is None or jwk.get("kid") == kid:
            if jwk.get("kty") != "RSA":
                continue
            try:
                return PyJWK.from_dict(jwk).key
            except (InvalidTokenError, ValueError) as exc:
                raise _unauthorized() from exc
    raise _unauthorized("JWT signing key was not found")


def extract_roles(claims: dict[str, Any]) -> tuple[str, ...]:
    roles: list[str] = []
    realm = claims.get("realm_access")
    if isinstance(realm, dict):
        realm_roles = realm.get("roles")
        if isinstance(realm_roles, list):
            roles.extend(str(item) for item in realm_roles)
    raw = claims.get("roles")
    if isinstance(raw, list):
        roles.extend(str(item) for item in raw)
    return tuple(sorted(set(roles)))


def tenant_id_from_claims(claims: dict[str, Any]) -> UUID:
    raw = claims.get("tenant_id", claims.get("tid"))
    if raw is None:
        raise _unauthorized("tenant_id claim is required")
    try:
        return UUID(str(raw))
    except ValueError as exc:
        raise _unauthorized("tenant_id claim must be a UUID") from exc


def verify_access_token(token: str) -> CurrentUser:
    _header_alg(token)
    issuer = oidc_issuer()
    audience = oidc_audience()
    if not issuer or not audience:
        raise HTTPException(status_code=503, detail="OIDC is not configured")
    try:
        claims = jwt.decode(
            token,
            key=_signing_key(token),
            algorithms=list(ALLOWED_ALGS),
            audience=audience,
            issuer=issuer,
            options={"require": ["exp", "iss", "sub"]},
        )
    except InvalidTokenError as exc:
        raise _unauthorized() from exc
    return CurrentUser(
        sub=str(claims["sub"]),
        tenant_id=tenant_id_from_claims(claims),
        email=str(claims["email"]) if claims.get("email") else None,
        roles=extract_roles(claims),
    )


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> CurrentUser:
    if authorization is None or not authorization.lower().startswith("bearer "):
        raise _unauthorized()
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise _unauthorized()
    return verify_access_token(token)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
