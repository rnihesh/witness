"""Verify the Forge Invocation Token (FIT) on every call from Atlassian, and read the forwarded OAuth tokens.

Identity comes only from the verified FIT, never from request bodies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request

from witness_api.settings import settings

_jwks: jwt.PyJWKClient | None = None


def _client() -> jwt.PyJWKClient:
    global _jwks
    if _jwks is None:
        _jwks = jwt.PyJWKClient(settings.forge_jwks_url, cache_keys=True, lifespan=3600)
    return _jwks


@dataclass
class ForgeContext:
    installation_id: str
    cloud_id: str
    api_base_url: str
    principal: str | None
    user_token: str | None  # x-forge-oauth-user: act as the invoking user (4 h max)
    system_token: str | None  # x-forge-oauth-system: act as the app
    claims: dict[str, Any]


def _from_claims(claims: dict[str, Any], request: Request) -> ForgeContext:
    app = claims.get("app") or {}
    ctx = claims.get("context") or {}
    api = (app.get("apiBaseUrl") or app.get("apiBaseURL") or "").rstrip("/")
    return ForgeContext(
        installation_id=str(app.get("installationId") or ""),
        cloud_id=str(ctx.get("cloudId") or ""),
        api_base_url=api,
        principal=claims.get("principal") or claims.get("sub"),
        user_token=request.headers.get("x-forge-oauth-user"),
        system_token=request.headers.get("x-forge-oauth-system"),
        claims=claims,
    )


def _verify(request: Request, product: str) -> ForgeContext:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(401, "missing invocation token")
    token = auth.split(" ", 1)[1]
    if settings.dev_skip_fit:  # local simulator only; never set in a deployed environment
        claims = jwt.decode(token, options={"verify_signature": False})
        return _from_claims(claims, request)
    try:
        key = _client().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            audience=settings.app_ari(product),
            issuer="forge/invocation-token",
            options={"require": ["exp", "iss", "aud"]},
        )
    except jwt.PyJWTError as e:
        raise HTTPException(401, "invalid invocation token") from e
    return _from_claims(claims, request)


# Plain (not async) dependencies: FastAPI runs them in a thread, so a slow key fetch never blocks the event loop.
def verify_jira(request: Request) -> ForgeContext:
    return _verify(request, "jira")


def verify_bitbucket(request: Request) -> ForgeContext:
    return _verify(request, "bitbucket")


Forge = Annotated[ForgeContext, Depends(verify_jira)]
BitbucketForge = Annotated[ForgeContext, Depends(verify_bitbucket)]
