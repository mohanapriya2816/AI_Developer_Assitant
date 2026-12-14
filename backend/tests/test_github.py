"""Step 5 tests. GitHub's real server is replaced by tests/fake_github_server.py."""
import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from mcp.client.stdio import StdioServerParameters, stdio_client

from app.mcp_client.client import MCPClient, MCPToolError
from app.mcp_client.github import (
    GITHUB_MCP_URL,
    GITHUB_READ_ONLY_TOOLS,
    GitHubError,
    GitHubRepo,
    build_http_client,
    github_headers,
    parse_github_repo,
)

FAKE_SERVER = Path(__file__).parent / "fake_github_server.py"


def run(coro):
    return asyncio.run(coro)


def fake_client(marker: Path) -> MCPClient:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(FAKE_SERVER)],
        env={**os.environ, "FAKE_GITHUB_MARKER": str(marker)},
    )
    return MCPClient(lambda: stdio_client(params), allowed_tools=GITHUB_READ_ONLY_TOOLS)


# ------------------------------------------------------------ reference parsing
@pytest.mark.parametrize("text", [
    "octocat/Hello-World",
    "https://github.com/octocat/Hello-World",
    "https://github.com/octocat/Hello-World.git",
    "github.com/octocat/Hello-World/tree/main/src",
    "  https://www.github.com/octocat/Hello-World/  ",
])
def test_parse_valid_references(text):
    assert parse_github_repo(text) == ("octocat", "Hello-World")


@pytest.mark.parametrize("text", ["", "octocat", "a/b/c", "https://github.com/onlyowner",
                                  "octo cat/repo", "owner/..", "owner/re;po", "https://evil.com/a/b"])
def test_parse_invalid_references(text):
    with pytest.raises(GitHubError):
        parse_github_repo(text)


# ------------------------------------------------------------ token and headers
def test_headers_carry_token_and_readonly_flag():
    headers = github_headers("ghp_example")
    assert headers["Authorization"] == "Bearer ghp_example"
    assert headers["X-MCP-Readonly"] == "true"


def test_missing_token_gives_clear_error_without_network():
    with pytest.raises(GitHubError, match="GITHUB_PERSONAL_ACCESS_TOKEN"):
        github_headers("")


def test_http_client_is_built_with_headers_and_no_network():
    client = build_http_client("ghp_example")
    assert client.headers["authorization"] == "Bearer ghp_example"
    assert client.headers["x-mcp-readonly"] == "true"


def test_endpoint_is_githubs_official_server():
    assert GITHUB_MCP_URL == "https://api.githubcopilot.com/mcp/"


def test_allowlist_contains_no_write_tools():
    for name in GITHUB_READ_ONLY_TOOLS:
        assert not any(w in name for w in ("create", "update", "delete", "push", "merge", "write", "fork"))


# ------------------------------------------------------------ allowlist over real MCP
def test_write_tool_is_hidden_blocked_and_never_executed(tmp_path):
    marker = tmp_path / "write_happened.txt"

    async def go():
        async with fake_client(marker) as client:
            names = {t["name"] for t in await client.list_tools()}
            with pytest.raises(MCPToolError, match="not allowed"):
                await client.call_tool("create_or_update_file", {
                    "owner": "a", "repo": "b", "branch": "main",
                    "path": "x.txt", "content": "hi", "message": "m"})
            return names

    names = run(go())
    # The fake server offers 5 tools; only its 4 read tools may be visible.
    assert names == {"get_file_contents", "get_repository_tree", "search_code", "list_branches"}
    assert not marker.exists()


# ------------------------------------------------------------ GitHubRepo wrapper
def test_wrapper_sends_correct_arguments(tmp_path):
    async def go():
        async with fake_client(tmp_path / "m") as client:
            repo = GitHubRepo.from_reference(client, "https://github.com/octocat/Hello-World", ref="dev")
            return (
                json.loads(await repo.read_file("src/app.py")),
                json.loads(await repo.list_directory("")),
                json.loads(await repo.get_tree("src/")),
                json.loads(await repo.search_code("TODO")),
                json.loads(await repo.list_branches()),
            )

    read, listing, tree, search, branches = run(go())
    assert read["args"] == {"owner": "octocat", "repo": "Hello-World", "path": "src/app.py", "ref": "dev"}
    assert listing["args"]["path"] == "/"
    assert tree["args"]["recursive"] is True
    assert tree["args"]["tree_sha"] == "dev"
    assert tree["args"]["path_filter"] == "src/"
    assert search["args"]["query"] == "TODO repo:octocat/Hello-World"
    assert branches["args"] == {"owner": "octocat", "repo": "Hello-World"}


def test_wrapper_leaves_out_empty_arguments():
    repo = GitHubRepo(client=None, owner="octocat", repo="Hello-World")      # no ref given
    assert repo._args(path="README.md", ref=repo.ref) == {
        "owner": "octocat", "repo": "Hello-World", "path": "README.md"}


# ------------------------------------------------------------ embedded file contents
def test_file_contents_sent_as_embedded_resource_are_returned(tmp_path):
    """Regression: GitHub sends file text as an attachment; it must not be dropped."""
    async def go():
        async with fake_client(tmp_path / "m") as client:
            repo = GitHubRepo(client, "octocat", "Hello-World")
            return (await repo.read_file("embedded.txt"),
                    await repo.read_file("blob.txt"),
                    await repo.read_file("image.bin"))

    embedded, blob, binary = run(go())
    assert "successfully downloaded" in embedded
    assert "hello from the file" in embedded
    assert blob == "blob text"
    assert binary == "[binary content omitted]"
