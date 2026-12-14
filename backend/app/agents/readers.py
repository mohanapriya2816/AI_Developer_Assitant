"""How the workflow reads a repository, through MCP.

The workflow only knows the `RepoReader` interface. `LocalReader` implements it with
our own MCP server (resources, tools and prompts from Steps 3 and 4). A GitHub reader
can implement the same two methods later.
"""
import json
import re
from dataclasses import dataclass, field
from typing import Protocol

from app.mcp_client.client import MCPClient, MCPToolError

DOC_FILES = ("README.md", "readme.md", "requirements.txt", "package.json", "pyproject.toml")
MAX_KEY_FILES = 3
_LINE_NO = re.compile(r"^\d+: ", re.MULTILINE)


@dataclass
class Overview:
    metadata: str                                   # JSON text from the repo://structure resource
    key_files: dict[str, str] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)  # source files chosen for review


class RepoReader(Protocol):
    label: str

    async def overview(self, max_files: int) -> Overview: ...

    async def review_prompt(self, path: str) -> str: ...


class LocalReader:
    """Reads a local folder through an already-connected MCPClient."""

    def __init__(self, client: MCPClient, label: str):
        self.client, self.label = client, label

    async def overview(self, max_files: int) -> Overview:
        structure = await self.client.read_resource("repo://structure")
        info = json.loads(structure)
        key_files: dict[str, str] = {}
        for path in info.get("key_files", []):
            if path in DOC_FILES and len(key_files) < MAX_KEY_FILES:
                numbered = await self.client.call_tool("read_file", {"path": path})
                key_files[path] = _LINE_NO.sub("", numbered)       # drop "12: " prefixes
        listing = await self.client.call_tool("list_code_files", {"limit": max_files})
        files = [item["path"] for item in json.loads(listing)]
        return Overview(metadata=structure, key_files=key_files, files=files)

    async def review_prompt(self, path: str) -> str:
        try:
            return await self.client.get_prompt("review_code", {"file_path": path})
        except MCPToolError:
            # The server hides the real cause; the usual ones are listed here.
            raise MCPToolError("could not read the file (binary, missing or outside the repository)") from None
