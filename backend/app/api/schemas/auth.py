"""Strict request and response contracts for authentication routes."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    """Credentials for an account provisioned by the local operator CLI."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        return value.lower()


class AuthResponse(BaseModel):
    """Safe session information; the bearer token is only set in an HttpOnly cookie."""

    session_id: UUID
    role: Literal["operator", "approver", "demo"]
    mode: Literal["replay"]
    expires_at: datetime
    is_demo: bool
    simulated_approval: bool
    csrf_token: str


class MeResponse(AuthResponse):
    """Current session details and server-calculated permissions."""

    can_create_runs: bool
    can_approve: bool
    can_use_live: Literal[False] = False
