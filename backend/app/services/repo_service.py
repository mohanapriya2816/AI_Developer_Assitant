"""Repository operations used by the API. Plain async functions: no FastAPI code here.

Every function receives an already-open MCPClient, so all file access goes through MCP
and stays read-only and inside the repository folder.
"""
import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from app.config import Settings
from app.mcp_client.client import MCPClient
from app.mcp_client.github import GitHubError, parse_github_repo
from app.mcp_client.github_adapter import GitHubAdapter
from app.mcp_server.repo_tools import IGNORED_DIRS, LANGUAGES

_LINE_NO = re.compile(r"^\d+: ?", re.MULTILINE)
MAX_FILE_CHARS_FOR_UI = 200_000


class RepoAccessError(Exception):
    """The folder is outside ALLOWED_REPO_ROOT or does not exist."""


GITHUB_PREFIX = "github:"


def is_github(repo: str) -> bool:
    return repo.startswith(GITHUB_PREFIX)


def repo_label(repo: str) -> str:
    """Short display name: the folder name, or the GitHub repository name."""
    return repo.rsplit("/", 1)[-1] if is_github(repo) else Path(repo).name


def resolve_repo(settings: Settings, path: str) -> str:
    """Return the real folder path (or 'github:owner/repo') if allowed; otherwise raise RepoAccessError."""
    if is_github(path):
        if not settings.github_configured:
            raise RepoAccessError("Set GITHUB_PERSONAL_ACCESS_TOKEN in backend/.env to open GitHub repositories")
        try:
            owner, repo = parse_github_repo(path[len(GITHUB_PREFIX):])
        except GitHubError as exc:
            raise RepoAccessError(str(exc)) from None
        return f"{GITHUB_PREFIX}{owner}/{repo}"
    if not settings.filesystem_root_configured:
        raise RepoAccessError("ALLOWED_REPO_ROOT is not configured in backend/.env")
    if not settings.is_allowed_repo(path):
        # Same message whether the folder is missing or forbidden: reveals nothing about the disk.
        raise RepoAccessError("That folder is not available. Choose a project inside ALLOWED_REPO_ROOT.")
    return str(Path(path).expanduser().resolve())


def list_projects(settings: Settings) -> list[dict]:
    """Sub-folders of ALLOWED_REPO_ROOT that can be opened as projects."""
    if not settings.filesystem_root_configured:
        return []
    root = Path(settings.allowed_repo_root).resolve()
    projects = [
        {"name": p.name, "path": str(p)}
        for p in sorted(root.iterdir(), key=lambda p: p.name.lower())
        if p.is_dir() and not p.name.startswith(".") and p.name not in IGNORED_DIRS
    ]
    return projects


@asynccontextmanager
async def open_repo(path: str, settings: Settings | None = None) -> AsyncIterator[MCPClient]:
    if is_github(path):
        from app.config import get_settings
        owner, repo = parse_github_repo(path[len(GITHUB_PREFIX):])
        async with GitHubAdapter((settings or get_settings()).github_token, owner, repo) as client:
            yield client
        return
    async with MCPClient.for_local_repo(path) as client:
        yield client


def strip_line_numbers(numbered: str) -> str:
    return _LINE_NO.sub("", numbered)


def language_for(path: str) -> str:
    return LANGUAGES.get(Path(path).suffix.lower(), "Text")


async def repo_summary(client: MCPClient) -> dict:
    """Metadata + folder tree, from the MCP resources."""
    metadata = json.loads(await client.read_resource("repo://metadata"))
    structure = json.loads(await client.read_resource("repo://structure"))
    return {**metadata, "tree": structure["tree"], "file_extensions": structure["file_extensions"]}


async def list_dir(client: MCPClient, relative: str = ".") -> list[dict]:
    """Entries of one folder: [{'name', 'type': 'dir'|'file', 'path'}], folders first."""
    text = await client.call_tool("list_directory", {"path": relative or "."})
    base = "" if relative in ("", ".") else relative.strip("/") + "/"
    entries = []
    for line in text.splitlines():
        if line.startswith("[DIR]"):
            name = line[5:].strip().rstrip("/")
            entries.append({"name": name, "type": "dir", "path": base + name})
        elif line.startswith("[FILE]"):
            name = line[6:].strip()
            entries.append({"name": name, "type": "file", "path": base + name})
    return entries


async def read_file_for_ui(client: MCPClient, path: str) -> dict:
    numbered = await client.call_tool("read_file", {"path": path})
    content = strip_line_numbers(numbered)
    truncated = content.rstrip().endswith("[truncated]")
    return {
        "path": path,
        "language": language_for(path),
        "content": content[:MAX_FILE_CHARS_FOR_UI],
        "line_count": content.count("\n") + 1 if content else 0,
        "truncated": truncated or len(content) > MAX_FILE_CHARS_FOR_UI,
    }
