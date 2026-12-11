"""Start the API with the event loop required by async psycopg on Windows."""

import asyncio
import sys

import uvicorn


def main() -> None:
    """Select a psycopg-compatible loop before Uvicorn creates its event loop."""
    loop = "run_api:selector_loop_factory" if sys.platform == "win32" else "asyncio"
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, loop=loop)


def selector_loop_factory(use_subprocess: bool = False) -> asyncio.AbstractEventLoop:
    """Create the selector loop required by psycopg's Windows async driver."""
    del use_subprocess
    return asyncio.SelectorEventLoop()


if __name__ == "__main__":
    main()
