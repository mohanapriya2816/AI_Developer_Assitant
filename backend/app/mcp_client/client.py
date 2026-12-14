"""MCP client used by the backend (built on the official Python MCP SDK).

One class talks to any MCP server, whatever the transport:
  * stdio  - a local subprocess (our own repo server)
  * HTTP   - a remote server (GitHub's official MCP server, see github.py)

Usage:
    async with MCPClient.for_local_repo("/path/to/repo") as client:
        tools = await client.list_tools()
        text = await client.call_tool("read_file", {"path": "README.md"})

Read-only safety: pass `allowed_tools` and the client will neither list nor call any
other tool, no matter what the server offers. This is a second lock on top of the
server's own read-only mode.
"""
import base64
import sys
from collections.abc import Callable, Iterable
from contextlib import AbstractAsyncContextManager, AsyncExitStack
from pathlib import Path
from typing import Any

from mcp import ClientSession, MCPError
from mcp.client.stdio import StdioServerParameters, stdio_client

BACKEND_DIR = Path(__file__).resolve().parents[2]

# A transport factory returns an async context manager that yields (read, write) streams.
TransportFactory = Callable[[], AbstractAsyncContextManager[tuple[Any, Any]]]


def content_to_text(block: Any) -> str | None:
    """Turn one MCP content block into text.

    Servers can return text directly, or attach a file as an 'embedded resource'
    (GitHub does this for get_file_contents). Both are handled; binary data is skipped.
    """
    text = getattr(block, "text", None)
    if text is not None:
        return text
    resource = getattr(block, "resource", None)
    if resource is not None:
        if getattr(resource, "text", None) is not None:
            return resource.text
        blob = getattr(resource, "blob", None)
        if blob:
            try:
                return base64.b64decode(blob, validate=True).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                return "[binary content omitted]"
    return None


class MCPToolError(Exception):
    """The MCP server reported an error, or the tool is not allowed."""


class MCPClient:
    def __init__(self, transport: TransportFactory, allowed_tools: Iterable[str] | None = None):
        self._transport = transport
        self._allowed = frozenset(allowed_tools) if allowed_tools is not None else None
        self._stack = AsyncExitStack()
        self._session: ClientSession | None = None

    @classmethod
    def for_local_repo(cls, repo_path: str) -> "MCPClient":
        """Client for our own read-only repo server, pointed at one repository folder."""
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.mcp_server.repo_server", str(repo_path)],
            cwd=str(BACKEND_DIR),
        )
        return cls(lambda: stdio_client(params))

    async def __aenter__(self) -> "MCPClient":
        read, write = await self._stack.enter_async_context(self._transport())
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        await self._session.initialize()
        return self

    async def __aexit__(self, *exc_info) -> None:
        await self._stack.aclose()
        self._session = None

    @property
    def session(self) -> ClientSession:
        if self._session is None:
            raise RuntimeError("MCPClient is not connected; use 'async with MCPClient...'")
        return self._session

    async def _request(self, awaitable):
        """Await an SDK call; turn the SDK's protocol errors into our own MCPToolError."""
        try:
            return await awaitable
        except MCPError as exc:
            raise MCPToolError(str(exc)) from None

    # ------------------------------------------------------------------ tools
    async def list_tools(self) -> list[dict]:
        result = await self.session.list_tools()
        return [
            {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
            for t in result.tools
            if self._allowed is None or t.name in self._allowed
        ]

    async def call_tool(self, name: str, arguments: dict | None = None) -> str:
        if self._allowed is not None and name not in self._allowed:
            raise MCPToolError(f"Tool '{name}' is not allowed (read-only mode)")
        result = await self._request(self.session.call_tool(name, arguments or {}))
        parts = (content_to_text(c) for c in result.content)
        text = "\n".join(p for p in parts if p is not None)
        if result.is_error:
            raise MCPToolError(text or f"Tool '{name}' failed")
        return text

    # -------------------------------------------------------------- resources
    async def list_resources(self) -> list[dict]:
        result = await self.session.list_resources()
        return [
            {"uri": str(r.uri), "name": r.name, "description": r.description or "",
             "mime_type": r.mime_type}
            for r in result.resources
        ]

    async def read_resource(self, uri: str) -> str:
        result = await self._request(self.session.read_resource(uri))
        return "\n".join(c.text for c in result.contents if getattr(c, "text", None) is not None)

    # --------------------------------------------------------------- prompts
    async def list_prompts(self) -> list[dict]:
        result = await self.session.list_prompts()
        return [
            {"name": p.name, "description": p.description or "",
             "arguments": [{"name": a.name, "required": bool(a.required)} for a in (p.arguments or [])]}
            for p in result.prompts
        ]

    async def get_prompt(self, name: str, arguments: dict[str, str] | None = None) -> str:
        """Return the finished prompt text, ready to send to the LLM."""
        result = await self._request(self.session.get_prompt(name, arguments or {}))
        return "\n".join(
            m.content.text for m in result.messages if getattr(m.content, "text", None) is not None
        )
