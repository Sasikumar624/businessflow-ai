"""Regenerate platform locks from declared intent using the pinned resolver."""

import argparse
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail when regeneration changes locks")
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12) or sys.platform not in {"linux", "win32"}:
        parser.error("Locks require Python 3.12 on Linux or Windows")
    if version("pip-tools") != "7.7.0":
        parser.error("Install pip-tools==7.7.0 before generating locks")
    backend = Path(__file__).resolve().parents[1] / "backend"
    platform = "windows" if sys.platform == "win32" else "linux"
    runtime = backend / f"requirements-{platform}.lock.txt"
    development = backend / f"requirements-dev-{platform}.lock.txt"
    previous = {
        path: path.read_bytes() if path.exists() else None for path in (runtime, development)
    }
    common = [
        sys.executable,
        "-m",
        "piptools",
        "compile",
        "--strip-extras",
        "--no-emit-index-url",
        "--no-emit-trusted-host",
    ]
    runtime_args = [] if platform == "linux" else ["--constraint", "requirements-linux.lock.txt"]
    subprocess.run(
        [*common, *runtime_args, "--output-file", runtime.name, "pyproject.toml"],
        cwd=backend,
        check=True,
    )
    subprocess.run(
        [
            *common,
            "--allow-unsafe",
            "--extra",
            "dev",
            "--constraint",
            runtime.name,
            "--output-file",
            development.name,
            "pyproject.toml",
        ],
        cwd=backend,
        check=True,
    )
    for path in (runtime, development):
        path.write_text(path.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    changed = [path.name for path in previous if path.read_bytes() != previous[path]]
    if args.check and changed:
        print("Dependency locks changed; review regenerated files: " + ", ".join(changed))
        raise SystemExit(1)
    print(f"{platform} runtime/development locks verified" if args.check else "Locks regenerated")


if __name__ == "__main__":
    main()
