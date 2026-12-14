"""GitHub access through GitHub's official remote MCP server.

* Connection: Streamable HTTP to https://api.githubcopilot.com/mcp/ with
  `Authorization: Bearer <token>`.  The token stays on the backend.
* Read-only, three locks:
    1. use a fine-grained token that only has read permissions (your choice, see README)
    2. send the `X-MCP-Readonly: true` header so the server hides its write tools
    3. our client only lists/calls the tool names in GITHUB_READ_ONLY_TOOLS
"""
import re
from contextlib import asynccontextmanager

from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from app.mcp_client.client import MCPClient

GITHUB_MCP_URL = "https://api.githubcopilot.com/mcp/"

GITHUB_READ_ONLY_TOOLS = frozenset({
    "get_file_contents",      # read a file or list a directory
    "get_repository_tree",    # whole folder tree
    "search_code",            # search code across the repo
    "list_branches",
    "list_commits",
    "get_commit",
})

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_URL_RE = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+)", re.IGNORECASE)


class GitHubError(Exception):
    """Bad repository reference or missing token."""


def parse_github_repo(text: str) -> tuple[str, str]:
    """Accept 'owner/repo' or a github.com URL. Returns (owner, repo)."""
    text = (text or "").strip()
    match = _URL_RE.match(text)
    if match:
        owner, repo = match.group(1), match.group(2)
    else:
        parts = text.strip("/").split("/")
        if len(parts) != 2:
            raise GitHubError("Use the form 'owner/repo' or https://github.com/owner/repo")
        owner, repo = parts
    repo = repo.removesuffix(".git")
    if not (_REPO_RE.match(owner) and _REPO_RE.match(repo)) or {owner, repo} & {".", ".."}:
        raise GitHubError("Invalid repository name")
    return owner, repo


def github_headers(token: str) -> dict[str, str]:
    if not token:
        raise GitHubError("GITHUB_PERSONAL_ACCESS_TOKEN is not set in backend/.env")
    return {"Authorization": f"Bearer {token}", "X-MCP-Readonly": "true"}


def build_http_client(token: str):
    """httpx client carrying the auth headers (no network call is made here)."""
    return create_mcp_http_client(headers=github_headers(token))


def github_client(token: str, url: str = GITHUB_MCP_URL) -> MCPClient:
    @asynccontextmanager
    async def transport():
        async with build_http_client(token) as http:
            async with streamable_http_client(url, http_client=http) as streams:
                yield streams

    return MCPClient(transport, allowed_tools=GITHUB_READ_ONLY_TOOLS)


class GitHubRepo:
    """Readable operations on ONE GitHub repository, built on an open MCPClient.

    Results are the raw text returned by GitHub's MCP server.
    """

    def __init__(self, client: MCPClient, owner: str, repo: str, ref: str | None = None):
        self.client, self.owner, self.repo, self.ref = client, owner, repo, ref

    @classmethod
    def from_reference(cls, client: MCPClient, reference: str, ref: str | None = None) -> "GitHubRepo":
        owner, repo = parse_github_repo(reference)
        return cls(client, owner, repo, ref)

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"

    def _args(self, **extra) -> dict:
        args = {"owner": self.owner, "repo": self.repo, **extra}
        return {k: v for k, v in args.items() if v is not None}

    async def read_file(self, path: str) -> str:
        return await self.client.call_tool("get_file_contents", self._args(path=path, ref=self.ref))

    async def list_directory(self, path: str = "") -> str:
        return await self.client.call_tool("get_file_contents", self._args(path=path or "/", ref=self.ref))

    async def get_tree(self, path_filter: str | None = None) -> str:
        return await self.client.call_tool(
            "get_repository_tree",
            self._args(tree_sha=self.ref, recursive=True, path_filter=path_filter),
        )

    async def search_code(self, query: str) -> str:
        scoped = f"{query} repo:{self.full_name}"
        return await self.client.call_tool("search_code", {"query": scoped})

    async def list_branches(self) -> str:
        return await self.client.call_tool("list_branches", self._args())
