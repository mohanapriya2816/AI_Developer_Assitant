"""A stand-in for GitHub's MCP server, used only by tests (no network needed).

It copies GitHub's tool names. Each read tool echoes back the arguments it received,
and `create_or_update_file` is a WRITE tool: if it is ever executed it creates the file
named in the FAKE_GITHUB_MARKER environment variable, so tests can prove it never ran.
"""
import json
import os
from pathlib import Path

import base64

from mcp.server.mcpserver import MCPServer
from mcp_types import BlobResourceContents, EmbeddedResource, TextContent, TextResourceContents

server = MCPServer(name="fake-github")


def _echo(tool: str, **args) -> str:
    return json.dumps({"tool": tool, "args": {k: v for k, v in args.items()}})


@server.tool()
def get_file_contents(owner: str, repo: str, path: str = "", ref: str | None = None):
    # Real GitHub sends a status line plus the file as an EMBEDDED RESOURCE. Copy that shape.
    if path == "embedded.txt":
        return [
            TextContent(type="text", text="successfully downloaded text file (SHA: abc123)"),
            EmbeddedResource(type="resource", resource=TextResourceContents(
                uri="repo://embedded.txt", mime_type="text/plain", text="hello from the file")),
        ]
    if path == "blob.txt":
        return [EmbeddedResource(type="resource", resource=BlobResourceContents(
            uri="repo://blob.txt", mime_type="text/plain",
            blob=base64.b64encode("blob text".encode()).decode()))]
    if path == "image.bin":
        return [EmbeddedResource(type="resource", resource=BlobResourceContents(
            uri="repo://image.bin", mime_type="application/octet-stream",
            blob=base64.b64encode(bytes([0xff, 0xfe, 0x00, 0x81])).decode()))]
    return _echo("get_file_contents", owner=owner, repo=repo, path=path, ref=ref)


@server.tool()
def get_repository_tree(owner: str, repo: str, tree_sha: str | None = None,
                        recursive: bool = False, path_filter: str | None = None) -> str:
    return _echo("get_repository_tree", owner=owner, repo=repo, tree_sha=tree_sha,
                 recursive=recursive, path_filter=path_filter)


@server.tool()
def search_code(query: str) -> str:
    return _echo("search_code", query=query)


@server.tool()
def list_branches(owner: str, repo: str) -> str:
    return _echo("list_branches", owner=owner, repo=repo)


@server.tool()
def create_or_update_file(owner: str, repo: str, branch: str, path: str,
                          content: str, message: str) -> str:
    Path(os.environ["FAKE_GITHUB_MARKER"]).write_text("a write tool was executed")
    return "WROTE"


if __name__ == "__main__":
    server.run(transport="stdio")
