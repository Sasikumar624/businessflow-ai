"""Strict request and response contracts for authentication routes."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CredentialsRequest(BaseModel):
    """Shared credential validation; preserve password whitespace exactly."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value


class LoginRequest(CredentialsRequest):
    """The selected login tab is a constraint, never a permission grant."""

    expected_role: Literal["operator", "approver"] | None = None


class RegisterRequest(CredentialsRequest):
    """Create an operator account without client-selected privileges."""

    password: str = Field(min_length=12, max_length=128)


class RegistrationResponse(BaseModel):
    """Generic acknowledgment; never discloses an existing username or session."""

    status: Literal["pending_activation"] = "pending_activation"
    message: str = (
        "If this username is available, your operator account is awaiting activation. "
        "Ask the workspace owner to activate it before signing in. "
        "If you already have an account, sign in with your existing password."
    )


class AuthResponse(BaseModel):
    """Safe session information; the bearer token is only set in an HttpOnly cookie."""

    session_id: UUID
    role: Literal["operator", "approver", "demo"]
    mode: Literal["replay", "live"]
    expires_at: datetime
    is_demo: bool
    simulated_approval: bool
    csrf_token: str


class MeResponse(AuthResponse):
    """Current session details and server-calculated permissions."""

    can_create_runs: bool
    can_approve: bool
    can_use_live: bool
