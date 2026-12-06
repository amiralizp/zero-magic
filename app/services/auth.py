"""Authentication rules: password hashing and signed-token identity.

This module is framework-free (ADR 0007). It imports the Argon2 and JWT
libraries directly, reads no HTTP request and returns no HTTP response. The
HTTP layer only turns a token into a caller; this module owns how tokens are
made, checked and rejected.

The installed ``argon2-cffi`` docs recommend one ``PasswordHasher`` instance
so parameters are validated once; its default is Argon2id with the RFC 9106
low-memory profile. The installed ``PyJWT`` docs require an explicit algorithm
list on decode, so HS256 is hard-coded here and never taken from the token.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from ..actors import AGENT_BUILDER, HUMAN_ADA, SEED_ACTORS
from ..domain_errors import AppError
from ..records import UserRecord
from ..repositories.factory import Repository
from ..schemas.actors import Actor, ActorRole
from . import audit as audit_svc

ALGORITHM = "HS256"
ISSUER = "gantry"
MIN_SECRET_LENGTH = 32
JWT_SECRET_PLACEHOLDER = "replace-with-at-least-32-random-characters"
_WEAK_SECRET_PREFIXES = ("replace-with", "change_me", "changeme")

_hasher = PasswordHasher()
_DUMMY_PASSWORD_HASH = _hasher.hash("dummy-password-for-timing-equalization")


def _dummy_verify_password(password: str) -> bool:
    return verify_password(_DUMMY_PASSWORD_HASH, password)


@dataclass(frozen=True)
class TokenIdentity:
    """The caller a signed token claims to be."""

    actor_id: str
    username: str
    role: ActorRole
    jti: str | None = None
    token_version: int = 1


def _require_secret(secret: str) -> None:
    secret_value = secret.strip()
    lowered = secret_value.lower()
    weak = (
        len(secret_value) < MIN_SECRET_LENGTH
        or secret_value == JWT_SECRET_PLACEHOLDER
        or lowered.startswith(_WEAK_SECRET_PREFIXES)
        or len(set(secret_value)) < 8
    )
    if weak:
        raise AppError(
            status_code=500,
            code="auth_misconfigured",
            message="JWT authentication is not configured correctly.",
        )


def hash_password(password: str) -> str:
    """Return an encoded Argon2 hash; the plaintext is never stored."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Check a password against a stored hash without leaking why it failed."""
    try:
        return bool(_hasher.verify(password_hash, password))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def issue_token(
    *,
    actor_id: str,
    username: str,
    role: ActorRole,
    secret: str,
    ttl_seconds: int,
    token_version: int = 1,
) -> str:
    """Sign a short-lived token whose subject is an actor id."""
    _require_secret(secret)
    now = datetime.now(timezone.utc)
    claims = {
        "iss": ISSUER,
        "sub": actor_id,
        "username": username,
        "role": role.value,
        "tv": int(token_version),
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_token(token: str, secret: str) -> TokenIdentity:
    """Verify signature, issuer and expiry, then return the claimed identity."""
    _require_secret(secret)
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["exp", "sub", "username", "role"]},
        )
    except jwt.PyJWTError as exc:
        raise AppError(
            status_code=401,
            code="invalid_token",
            message="The token is invalid or expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    actor_id = claims.get("sub")
    username = claims.get("username")
    role_value = claims.get("role")
    jti = claims.get("jti")
    tv = claims.get("tv", 1)
    if (
        not isinstance(actor_id, str)
        or not actor_id
        or not isinstance(username, str)
        or not username
        or not isinstance(role_value, str)
    ):
        raise AppError(
            status_code=401,
            code="invalid_token",
            message="The token is missing identity claims.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        role = ActorRole(role_value)
    except ValueError as exc:
        raise AppError(
            status_code=401,
            code="invalid_token",
            message="The token has an unknown role.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    if not isinstance(tv, int) or tv < 1:
        tv = 1
    return TokenIdentity(
        actor_id=actor_id,
        username=username,
        role=role,
        jti=jti if isinstance(jti, str) and jti else None,
        token_version=tv,
    )


def authenticate(
    store: Repository,
    username: str,
    password: str,
    *,
    secret: str,
    ttl_seconds: int,
) -> str:
    """Return a signed token for valid credentials, else a generic 401."""
    _require_secret(secret)
    user = store.get_user_by_username(username)
    if user is None:
        # S18 bootstraps usernames as actor ids (human:ada). Accept the short
        # legacy name so existing test fixtures and scripts keep working.
        for candidate in (f"human:{username}", f"agent:{username}"):
            user = store.get_user_by_username(candidate)
            if user is not None:
                break
    if user is None:
        _dummy_verify_password(password)
        password_ok = False
    else:
        password_ok = verify_password(user.password_hash, password)
    if not password_ok:
        # Never log the password or a hash; the username is the only subject.
        store.audit(
            "auth.login_failed",
            username,
            None,
            {"reason": "invalid_credentials"},
        )
        audit_svc.emit(
            actor_id=None,
            token_id=None,
            action="auth.login_failed",
            resource_type="auth",
            resource_id=username,
            after={"reason": "invalid_credentials"},
        )
        raise AppError(
            status_code=401,
            code="invalid_credentials",
            message="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = issue_token(
        actor_id=user.actor_id,
        username=user.username,
        role=user.role,
        secret=secret,
        ttl_seconds=ttl_seconds,
        token_version=int(getattr(user, "token_version", 1)),
    )
    claims = jwt.decode(token, options={"verify_signature": False})
    audit_svc.emit(
        actor_id=user.actor_id,
        token_id=claims.get("jti") if isinstance(claims.get("jti"), str) else None,
        action="auth.login_succeeded",
        resource_type="auth",
        resource_id=user.actor_id,
    )
    return token


def bootstrap_users(
    store: Repository,
    *,
    passwords: Mapping[str, str] | None = None,
    human_password: str | None = None,
    agent_password: str | None = None,
) -> list[UserRecord]:
    """Create one user per seeded actor if absent.

    Usernames are actor ids and roles come from the seeded actor. Passwords are
    random unless explicitly supplied (tests may supply deterministic values).
    Existing users are left untouched so a restart never overwrites a password.
    """

    supplied = dict(passwords or {})
    if human_password is not None:
        supplied.setdefault(HUMAN_ADA, human_password)
    if agent_password is not None:
        supplied.setdefault(AGENT_BUILDER, agent_password)

    created: list[UserRecord] = []
    for actor in SEED_ACTORS:
        if store.get_user_by_username(actor.id) is not None:
            continue
        password = supplied.get(actor.id) or secrets.token_urlsafe(24)
        created.append(
            store.create_user(
                username=actor.id,
                password_hash=hash_password(password),
                role=actor.role,
                actor_id=actor.id,
            )
        )
    return created


def _hash_invite_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def change_password(
    store: Repository,
    *,
    actor_id: str,
    current_password: str,
    new_password: str,
) -> None:
    if len(new_password) < 8:
        raise AppError(status_code=422, code="invalid_payload", message="New password must be at least 8 characters.")
    user = store.get_user_by_actor_id(actor_id)
    if user is None:
        raise AppError(status_code=401, code="invalid_token", message="The token names an unknown actor.", headers={"WWW-Authenticate": "Bearer"})
    if not verify_password(user.password_hash, current_password):
        raise AppError(status_code=400, code="invalid_current_password", message="Current password is incorrect.")
    updated = store.update_user_password(actor_id, hash_password(new_password))
    if updated is None:
        raise AppError(status_code=401, code="invalid_token", message="The token names an unknown actor.", headers={"WWW-Authenticate": "Bearer"})
    audit_svc.emit(actor_id=actor_id, token_id=None, action="auth.password_changed", resource_type="user", resource_id=user.id)


def create_invite(
    store: Repository,
    *,
    actor: "Actor",
    role: ActorRole,
    is_admin: bool,
    expires_in_hours: int = 48,
) -> dict[str, object]:
    # only admins may create invites
    if not getattr(actor, "is_admin", False):
        raise AppError(status_code=403, code="admin_only", message="Only an admin may create invites.")
    if is_admin and role is not ActorRole.HUMAN:
        raise AppError(status_code=422, code="invalid_payload", message="Admin invites must have role human.")
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_invite_token(raw_token)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=expires_in_hours)
    invite = store.create_invite(
        token_hash=token_hash,
        role=role,
        is_admin=bool(is_admin),
        created_by=actor.id,
        expires_at=expires_at,
    )
    audit_svc.emit(actor_id=actor.id, token_id=None, action="auth.invite_created", resource_type="invite", resource_id=invite.id, after={"role": role.value, "is_admin": bool(is_admin)})
    return {
        "invite_id": invite.id,
        "token": raw_token,
        "expires_at": invite.expires_at,
        "role": invite.role,
        "is_admin": invite.is_admin,
    }


def accept_invite(
    store: Repository,
    *,
    token: str,
    username: str,
    display_name: str,
    password: str,
) -> dict[str, object]:
    if len(password) < 8:
        raise AppError(status_code=422, code="invalid_payload", message="Password must be at least 8 characters.")
    token_hash = _hash_invite_token(token)
    now = datetime.now(timezone.utc)
    try:
        invite, user = store.accept_invite(
            token_hash=token_hash,
            username=username,
            display_name=display_name,
            password_hash=hash_password(password),
            now=now,
        )
    except Exception as exc:
        from ..repositories.errors import RepositoryIntegrityError, RepositoryNotFoundError
        if isinstance(exc, RepositoryNotFoundError):
            raise AppError(status_code=404, code="invite_not_found", message="Invite not found or invalid.") from exc
        if isinstance(exc, RepositoryIntegrityError):
            msg = str(exc)
            if "used" in msg:
                raise AppError(status_code=400, code="invite_used", message="This invite has already been used.") from exc
            if "expired" in msg:
                raise AppError(status_code=400, code="invite_expired", message="This invite has expired.") from exc
            if "username" in msg:
                raise AppError(status_code=409, code="username_taken", message="This username is already taken.") from exc
            if "actor" in msg:
                raise AppError(status_code=409, code="actor_exists", message="An actor with this identity already exists.") from exc
            raise AppError(status_code=400, code="invite_invalid", message="Invite could not be accepted.") from exc
        raise
    audit_svc.emit(actor_id=user.actor_id, token_id=None, action="auth.invite_accepted", resource_type="invite", resource_id=invite.id, after={"actor_id": user.actor_id})
    return {
        "ok": True,
        "actor_id": user.actor_id,
        "username": user.username,
        "role": user.role,
        "is_admin": bool(getattr(invite, "is_admin", False)),
    }
