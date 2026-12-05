"""Login and identity contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .actors import ActorRole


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


class AcceptInviteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    actor_id: str
    username: str
    role: ActorRole
    is_admin: bool
