"""HTTP health endpoints for the BusinessFlow AI service."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette import status
from starlette.middleware.cors import CORSMiddleware

from app.api.routers.auth import router as auth_router
from app.api.routers.runs import router as runs_router
from app.api.routers.workspace import router as workspace_router
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.logging import RequestLoggingMiddleware, configure_logging
from app.core.static import mount_dashboard
from app.db.session import database


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Release the shared database connection pool during application shutdown."""
    configure_logging()
    yield
    await database.dispose()


app = FastAPI(
    title="BusinessFlow AI",
    description="Human-approved customer onboarding workflow API.",
    version="0.1.0",
    lifespan=lifespan,
)
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(settings.allowed_origins()),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
app.include_router(auth_router)
app.include_router(runs_router)
app.include_router(workspace_router)
app.add_middleware(RequestLoggingMiddleware)


@app.exception_handler(ApiError)
async def api_error_handler(_: Request, error: ApiError) -> JSONResponse:
    """Return stable, non-sensitive error envelopes for expected API failures."""
    headers = {"Cache-Control": "no-store"}
    if error.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
        headers["Retry-After"] = "60"
    return JSONResponse(
        status_code=error.status_code,
        content={"error": {"code": error.code, "message": error.message}},
        headers=headers,
    )


@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    """Report that the API process is responding."""
    return {"status": "healthy"}


@app.get("/ready", tags=["operations"], responses={503: {"description": "Service is not ready"}})
async def readiness() -> JSONResponse:
    """Report ready only when PostgreSQL has the expected application schema."""
    if await database.is_ready():
        return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ready"})
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "not_ready", "reason": "database_unavailable_or_schema_pending"},
    )


# API, health and OpenAPI routes must precede the static export.
mount_dashboard(app, Path(__file__).resolve().parents[1] / "static")
