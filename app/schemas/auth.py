"""Login and identity contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .actors import ActorRole

_INVISIBLE_CHARS = frozenset("​‌‍⁠﻿ㅤᅟᅠ᠎⠀")


def _clean_visible_text(value: str, *, field_name: str = "value") -> str:
    cleaned = value.strip()
    visible = "".join(ch for ch in cleaned if ch not in _INVISIBLE_CHARS).strip()
    if not visible:
        raise ValueError(f"{field_name} must contain visible characters")
    return cleaned


def _clean_password(value: str) -> str:
    # Passwords may contain spaces, but must not be whitespace/invisible-only.
    visible = "".join(ch for ch in value if ch not in _INVISIBLE_CHARS and not ch.isspace())
    if not visible:
        raise ValueError("password must contain visible non-whitespace characters")
    return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class LoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class MeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor_id: str
    username: str
    role: ActorRole
    display_name: str
    is_admin: bool = False


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)

    @field_validator("new_password")
    @classmethod
    def _new_password(cls, value: str) -> str:
        return _clean_password(value)


class ChangePasswordResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True


class InviteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: ActorRole = ActorRole.HUMAN
    is_admin: bool = False
    expires_in_hours: int = Field(default=48, ge=1, le=24 * 14)


class InviteCreateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invite_id: str
    token: str
    expires_at: datetime
    role: ActorRole
    is_admin: bool


class AcceptInviteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=512)
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9._-]+$")
    display_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=8, max_length=200)

    @field_validator("display_name", mode="before")
    @classmethod
    def _display_name(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return _clean_visible_text(value, field_name="display_name")

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return _clean_password(value)


class AcceptInviteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    actor_id: str
    username: str
    role: ActorRole
    is_admin: bool
