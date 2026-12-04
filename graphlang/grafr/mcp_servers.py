"""The MCP servers of one run, for `RUN` with `executor: mcp` (through dd-mcp, `pip install "graflang[mcp]"`).

A node names its server inline, as one entry of the `mcpServers` JSON that Claude Code and Claude Desktop use:

    config:
      executor: mcp
      mcp:
        server: {command: npx, args: [-y, "@modelcontextprotocol/server-filesystem", /data]}
        tool: read_text_file

Nodes with the same `server` share one server process (or HTTP session) for the whole run. The root runtime owns the
pool and closes it when the run ends, like the kernels of kernel SOLVE nodes.
"""
from __future__ import annotations

import atexit
import hashlib
import json
import threading
from typing import Any, Dict, Optional


def server_name(spec: Dict[str, Any]) -> str:
    """A stable name for a server spec: the same spec is the same server."""
    return "mcp-" + hashlib.sha256(json.dumps(spec, sort_keys=True, default=str).encode()).hexdigest()[:12]


def server_label(spec: Dict[str, Any]) -> str:
    """What the log shows for a server: its URL host, or its command."""
    from urllib.parse import urlparse
    if spec.get("url"):
        return urlparse(str(spec["url"])).hostname or str(spec["url"])
    return str(spec.get("command", "?")).split()[0]


class McpServers:
    """The run's dd-mcp client, made when the first `executor: mcp` node runs."""

    def __init__(self) -> None:
        self._client = None
        self._lock = threading.Lock()

    def call(self, spec: Dict[str, Any], tool: str, arguments: Dict[str, Any], timeout: Optional[float]):
        """Call `tool` on the server `spec` describes; returns a dd_mcp.ToolResult. Raises ImportError without dd-mcp."""
        from dd_mcp import MCPClient, ServerConfig

        name = server_name(spec)
        with self._lock:
            if self._client is None:
                self._client = MCPClient([])
                atexit.register(self.close)         # a safety net if the runtime never reaches its `finally`
            client = self._client
        client.add_server(ServerConfig.from_dict(name, spec))
        return client.call_tool(name, tool, arguments, timeout=timeout)

    def close(self) -> None:
        with self._lock:
            client, self._client = self._client, None
        if client is not None:
            client.close()
