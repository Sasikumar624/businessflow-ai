"""Opaque session and CSRF token primitives."""

import hashlib
import hmac
import secrets

SESSION_COOKIE_NAME = "businessflow_session"
SESSION_TTL_SECONDS = 12 * 60 * 60
DEMO_SESSION_TTL_SECONDS = 60 * 60
CSRF_CONTEXT = b"businessflow-ai-csrf-v1"


def create_session_token() -> str:
    """Create a high-entropy bearer token; persist only its digest."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> bytes:
    """Hash a bearer token before database storage or lookup."""
    return hashlib.sha256(token.encode("utf-8")).digest()


def csrf_token_for_session(token: str) -> str:
    """Derive a separate CSRF token without storing or exposing the session token."""
    return hmac.new(token.encode("utf-8"), CSRF_CONTEXT, hashlib.sha256).hexdigest()


def csrf_token_matches(session_token: str, submitted_token: str | None) -> bool:
    """Constant-time validation for a session-bound CSRF token."""
    if submitted_token is None:
        return False
    return hmac.compare_digest(csrf_token_for_session(session_token), submitted_token)
