"""Capture real MCP stderr independently of Windows/SDK inherited pytest handles."""

import json
import sys
from uuid import UUID

from app.mcp_tools.contracts import ToolInvocation
from tests.conftest import run_db
from tests.test_mcp_tools import ExecutionFixture, _call_three_tools


def main() -> None:
    # Opaque trusted test context is read from stdin, never command arguments or logs.
    payload = json.load(sys.stdin)
    invocation = ToolInvocation.model_validate_json(json.dumps(payload.pop("invocation")))
    fixture = ExecutionFixture(
        invocation=invocation, **{key: UUID(value) for key, value in payload.items()}
    )
    print(json.dumps(run_db(_call_three_tools(fixture))))


if __name__ == "__main__":
    main()
