"""Read-only package smoke check, run inside the disposable runtime container."""

import importlib.util
import json
import os
import re
import shutil
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from app.core.config import Settings


def main() -> None:
    origin = f"http://127.0.0.1:{int(os.environ.get('PORT', '8000'))}"
    statuses: dict[str, int] = {}

    def fetch(path: str, expected: int) -> bytes:
        try:
            with urlopen(origin + path, timeout=10) as response:
                code, body = response.status, response.read()
        except HTTPError as error:
            code, body = error.code, error.read()
        assert code == expected, f"Unexpected HTTP status for {path}: {code}"
        statuses[path] = code
        if not isinstance(body, bytes):
            raise TypeError("HTTP smoke expected a byte response")
        return body

    assert json.loads(fetch("/health", 200)) == {"status": "healthy"}
    assert json.loads(fetch("/ready", 200)) == {"status": "ready"}
    html = fetch("/", 200).decode()
    assert fetch("/?run=synthetic-smoke", 200).decode() == html
    workspace = fetch("/workspace", 200).decode()
    assert fetch("/workspace?view=customers", 200).decode() == workspace
    assert "paths" in json.loads(fetch("/openapi.json", 200))
    fetch("/api/v1/auth/me", 401)
    fetch("/api/v1/workspace/customers", 401)
    assert json.loads(fetch("/api/v1/unknown", 404)) == {"detail": "Not Found"}
    assets = re.findall(r'(?:src|href)="(/_next/static/[^\"]+)"', html + workspace)
    assert assets, "Dashboard is missing exported assets"
    for asset in dict.fromkeys(assets):
        fetch(asset, 200)
    assert os.getuid() != 0
    assert Settings().llm_mode == "replay" and not Settings().llm_live_enabled
    assert not os.environ.get("GROQ_API_KEY")
    assert all(shutil.which(tool) is None for tool in ("node", "npm", "gcc", "cc"))
    assert importlib.util.find_spec("pytest") is None
    assert importlib.util.find_spec("piptools") is None
    assert not list(Path("/app").rglob(".env*"))
    print(
        json.dumps(
            {
                "statuses": statuses,
                "uid": os.getuid(),
                "mode": "replay",
                "runtime_build_tools": False,
                "project_env_files": 0,
            }
        )
    )


if __name__ == "__main__":
    main()
