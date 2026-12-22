"""Export routing preserves API boundaries and never exposes sibling files."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.static import mount_dashboard


def test_export_serves_index_assets_and_query_reload_without_swallowing_api(tmp_path: Path) -> None:
    export = tmp_path / "static"
    export.mkdir()
    (export / "index.html").write_text("<h1>Synthetic dashboard</h1>")
    (export / "workspace.html").write_text("<h1>Synthetic workspace</h1>")
    (export / "asset.js").write_text("console.log('synthetic');")
    (export / "api").mkdir()
    (export / "api" / "secret.html").write_text("must never serve")
    (tmp_path / "private.txt").write_text("private sibling")
    app = FastAPI()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "healthy"}

    mount_dashboard(app, export)
    client = TestClient(app)
    assert "Synthetic dashboard" in client.get("/?run=synthetic").text
    assert "Synthetic workspace" in client.get("/workspace").text
    assert "Synthetic workspace" in client.get("/workspace/?view=customers").text
    assert client.get("/missing-workspace").status_code == 404
    assert client.get("/asset.js").status_code == 200
    assert client.get("/health").json() == {"status": "healthy"}
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/api/secret.html").status_code == 404
    assert client.get("/api/v1/unknown").json() == {"detail": "Not Found"}
    assert client.get("/%2e%2e/private.txt").status_code == 404


def test_missing_export_preserves_backend_only_startup(tmp_path: Path) -> None:
    app = FastAPI()
    mount_dashboard(app, tmp_path / "absent")
    assert TestClient(app).get("/").status_code == 404
