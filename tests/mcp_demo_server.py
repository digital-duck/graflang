"""A small MCP server for tests/test_run_mcp.py, on the MCP SDK 1.x (FastMCP) or 2.x (MCPServer). Runs over stdio."""
from __future__ import annotations

import asyncio

try:
    from mcp.server.fastmcp import FastMCP as Server
    from mcp.server.fastmcp.exceptions import ToolError
except ImportError:
    from mcp.server.mcpserver import MCPServer as Server
    from mcp.server.mcpserver.exceptions import ToolError

mcp = Server("demo")
CALLS = {"n": 0}


@mcp.tool()
def total(numbers: str) -> int:
    """The sum of comma-separated integers."""
    return sum(int(x) for x in numbers.split(","))


@mcp.tool()
def shout(numbers: str) -> str:
    """Upper-case the text."""
    return numbers.upper()


@mcp.tool()
def stats(numbers: str) -> dict:
    """Count and sum of comma-separated integers."""
    values = [int(x) for x in numbers.split(",")]
    return {"count": len(values), "sum": sum(values)}


@mcp.tool()
def calls() -> int:
    """How many times this server process has been asked (shows two nodes share one process)."""
    CALLS["n"] += 1
    return CALLS["n"]


@mcp.tool()
def refuse(numbers: str) -> str:
    """Always reports an error."""
    raise ToolError(f"cannot add {numbers!r}")


@mcp.tool()
async def slow(numbers: str) -> str:
    """Takes longer than any test timeout."""
    await asyncio.sleep(10)
    return numbers


if __name__ == "__main__":
    mcp.run()
