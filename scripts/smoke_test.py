"""Start the installed server as a client would, over stdio, and call a few tools."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent

CALLS: tuple[tuple[str, dict[str, Any], str], ...] = (
    ("search_vipmp_docs", {"query": "create order"}, "create-order"),
    ("describe_vipmp_endpoint", {"method": "POST", "path": "/v3/customers"}, "resellerId"),
    ("vipmp_server_info", {}, "Adobe commit"),
)


async def main() -> int:
    """Run the checks.

    Returns:
        0 if every call answered as expected, 1 otherwise.
    """
    command = shutil.which("vipmp-docs-mcp", path=str(Path(sys.executable).parent))
    if command is None:
        print("vipmp-docs-mcp is not installed next to this Python")
        return 1
    server = StdioServerParameters(command=command, args=[], env=dict(os.environ))
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        started = await session.initialize()
        print(f"started {started.server_info.name} {started.server_info.version}")
        failures = 0
        for name, arguments, expected in CALLS:
            result = await session.call_tool(name, arguments)
            text = "".join(part.text for part in result.content if isinstance(part, TextContent))
            passed = not result.is_error and expected in text
            print(f"{'ok  ' if passed else 'FAIL'} {name}")
            failures += not passed
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
