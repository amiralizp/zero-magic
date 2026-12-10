"""FastAPI dependencies: settings, store, token identity, actors and limits.

Authentication ("who are you?") happens here: a signed bearer token is turned
into a token identity and then into a seeded actor. Authorization ("what may
you do?") stays in the service layer. A legacy identity header is deliberately
not read.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from ..ai.registry import ProviderRegistry
from ..config import Settings
from ..errors import AppError
from ..rate_limit import SlidingWindowLimiter
from ..repositories.factory import Repository
from ..schemas.actors import Actor, ActorRole
from ..services import audit as audit_svc
from ..services.auth import TokenIdentity, decode_token
from ..services.breakdown import BreakdownService
from ..services.prd_author import PRDAuthorService


def get_store(request: Request) -> Repository:
    return request.app.state.store


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_registry(request: Request) -> ProviderRegistry:
    return request.app.state.registry


def get_limiter(request: Request) -> SlidingWindowLimiter:
    return request.app.state.limiter


def get_login_limiter(request: Request) -> SlidingWindowLimiter:
    return request.app.state.login_limiter


def get_login_ip_limiter(request: Request) -> SlidingWindowLimiter:
    return request.app.state.login_ip_limiter


def get_chat_limiter(request: Request) -> SlidingWindowLimiter:
    return request.app.state.chat_limiter


def get_chat_proposals(request: Request):
    return request.app.state.chat_proposals


async def get_token_identity(request: Request) -> TokenIdentity:
    """Verify the Authorization header and return the claimed identity."""

    header = request.headers.get("Authorization")
    if not header:
        raise AppError(
            401,
            "missing_token",
            "Send Authorization: Bearer <token>.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AppError(
            401,
            "invalid_token",
            "Authorization must use the Bearer scheme.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    settings = get_settings(request)
    identity = decode_token(token.strip(), settings.jwt_secret)
    request.state.token_id = identity.jti
    request.state.actor_id = identity.actor_id
    audit_svc.current_token_id.set(identity.jti)
    audit_svc.current_actor_id.set(identity.actor_id)
    return identity


async def require_actor(
    identity: Annotated[TokenIdentity, Depends(get_token_identity)],
    store: Annotated[Repository, Depends(get_store)],
) -> Actor:
    actor = store.get_actor(identity.actor_id)
    user = store.get_user_by_actor_id(identity.actor_id)
    if actor is None or user is None:
        raise AppError(
            401,
            "invalid_token",
            "The token names an unknown actor.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # The repository is authoritative: token role/username claims are informational
    # only and never grant access. A stale or forged role claim is rejected.
    if identity.role is not actor.role or identity.role is not user.role:
        raise AppError(
            401,
            "invalid_token",
            "The token's role does not match the actor.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if int(getattr(identity, "token_version", 1)) != int(getattr(user, "token_version", 1)):
        raise AppError(
            401,
            "invalid_token",
            "The token has been revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    audit_svc.current_token_id.set(identity.jti)
    audit_svc.current_actor_id.set(actor.id)
    return actor


def require_human(
    actor: Annotated[Actor, Depends(require_actor)],
) -> Actor:
    if actor.role is not ActorRole.HUMAN:
        raise AppError(
            403,
            "human_only",
            "This action requires a human actor. Agents may comment and build.",
        )
    return actor


def get_breakdown_service(
    store: Annotated[Repository, Depends(get_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    registry: Annotated[ProviderRegistry, Depends(get_registry)],
    limiter: Annotated[SlidingWindowLimiter, Depends(get_limiter)],
) -> BreakdownService:
    return BreakdownService(store, settings, registry, limiter)


def get_prd_author_service(
    store: Annotated[Repository, Depends(get_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    registry: Annotated[ProviderRegistry, Depends(get_registry)],
    limiter: Annotated[SlidingWindowLimiter, Depends(get_limiter)],
) -> PRDAuthorService:
    return PRDAuthorService(store, settings, registry, limiter)
