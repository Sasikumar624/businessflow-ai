"""Serve the exported dashboard after API routes, without an API-to-HTML fallback."""

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope


class DashboardFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        normalized = path.replace("\\", "/").lstrip("/")
        if normalized == "api" or normalized.startswith("api/"):
            raise HTTPException(status_code=404)
        # Next's static export emits workspace.html; StaticFiles only resolves
        # directory indexes automatically. Map the known route explicitly.
        if normalized.rstrip("/") == "workspace":
            return await super().get_response("workspace.html", scope)
        return await super().get_response(path, scope)


def mount_dashboard(app: FastAPI, directory: Path) -> None:
    """Keep backend-only local development available when no export exists."""
    if directory.is_dir():
        app.mount("/", DashboardFiles(directory=directory, html=True), name="dashboard")
