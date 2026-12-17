"""Initialize LangGraph checkpoint tables for an explicitly selected database target."""

import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_ROOT))


def main() -> None:
    """Set up only the local loopback or explicitly named isolated test database."""
    from app.agent.checkpoints import open_postgres_checkpointer
    from app.core.config import Settings

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("local", "test", "hosted"), required=True)
    args = parser.parse_args()
    settings = Settings(database_target=args.target)
    database_url = settings.migration_url()

    async def setup() -> None:
        async with open_postgres_checkpointer(database_url) as checkpointer:
            await checkpointer.setup()

    if sys.platform == "win32":
        asyncio.run(setup(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(setup())
    print(f"LangGraph checkpoint schema is ready for target '{args.target}'.")


if __name__ == "__main__":
    main()
