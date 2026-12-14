"""Makes a GitHub repository look like a local one to the rest of the backend.

The services, chat, explain/docs routes and the LangGraph workflow all talk to a client with
`call_tool`, `read_resource` and `get_prompt` (what our local repo server offers). This adapter
offers the same three methods, but answers them from GitHub's official MCP server
(`get_repository_tree`, `get_file_contents`, `search_code`). Nothing else needs to know the
difference. It is read-only: only those read tools are ever called.

GitHub's reply format is parsed tolerantly (JSON list/dict or plain text lines), because the
exact shape is the server's to change.
"""
import json
import re
from collections import Counter
from pathlib import PurePosixPath

from app.mcp_client.client import MCPClient, MCPToolError
from app.mcp_client.github import GitHubRepo, github_client
from app.mcp_server import repo_prompts as rp
from app.mcp_server.repo_tools import (CODE_EXTENSIONS, KEY_FILES, LANGUAGES, MAX_READ_CHARS,
                                       is_ignored, _looks_like_test)

MAX_TREE_ENTRIES = 5000
MAX_CACHED_FILES = 60
SEARCH_FILES_TO_SCAN = 4
_DIR_TYPES = {"dir", "tree", "directory"}
_FILE_TYPES = {"file", "blob"}


def _items(data) -> list:
    """Find the list of entries inside whatever JSON shape was returned."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("tree", "entries", "items", "files", "contents"):
            if isinstance(data.get(key), list):
                return data[key]
    return []


def parse_entries(text: str) -> list[dict]:
    """Text from GitHub -> [{'path', 'type': 'file'|'dir', 'size'}]."""
    text = (text or "").strip()
    found: list[dict] = []
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if data is not None:
        for item in _items(data):
            if isinstance(item, str):
                path, kind, size = item, "file", 0
            elif isinstance(item, dict):
                path = item.get("path") or item.get("name")
                kind = str(item.get("type", "file")).lower()
                size = item.get("size") or 0
            else:
                continue
            if not path:
                continue
            if kind in _DIR_TYPES:
                found.append({"path": path.strip("/"), "type": "dir", "size": 0})
            elif kind in _FILE_TYPES or kind == "":
                found.append({"path": path.strip("/"), "type": "file", "size": int(size) if str(size).isdigit() else 0})
        return found
    for line in text.splitlines():                      # plain text fallback: one path per line
        line = re.sub(r"^\s*(\[(DIR|FILE)\]|[-*]|\d+:)\s*", "", line).strip()
        if line and not line.startswith(("{", "[", "#")) and " " not in line:
            found.append({"path": line.rstrip("/"), "type": "dir" if line.endswith("/") else "file", "size": 0})
    return found


def _safe_rel(path: str) -> str:
    path = (path or ".").replace("\\", "/").strip()
    if path in ("", "."):
        return "."
    parts = PurePosixPath(path).parts
    if path.startswith("/") or ".." in parts or "\x00" in path:
        raise MCPToolError("Invalid path")
    return "/".join(parts)


class GitHubAdapter:
    """Async context manager with call_tool / read_resource / get_prompt, backed by GitHub."""

    def __init__(self, token: str, owner: str, repo: str, client: MCPClient | None = None):
        self.owner, self.repo_name = owner, repo
        self._client = client or github_client(token)
        self._own_client = client is None
        self._repo: GitHubRepo | None = None
        self._files: dict[str, dict] = {}
        self._dirs: set[str] = set()
        self._cache: dict[str, str] = {}

    async def __aenter__(self) -> "GitHubAdapter":
        if self._own_client:
            await self._client.__aenter__()
        self._repo = GitHubRepo(self._client, self.owner, self.repo_name)
        try:
            await self._load_tree()
        except BaseException:
            await self.__aexit__(None, None, None)
            raise
        return self

    async def __aexit__(self, *exc_info) -> None:
        if self._own_client:
            await self._client.__aexit__(*exc_info)

    # ----------------------------------------------------------------- tree
    async def _load_tree(self) -> None:
        problem = (f"Could not read {self.owner}/{self.repo_name}. "
                   "Check the name and that your token can access it.")
        entries: list[dict] = []
        try:
            entries = parse_entries(await self._repo.get_tree())
        except MCPToolError:
            pass
        if not entries:                                  # fall back to listing the top folder
            try:
                entries = parse_entries(await self._repo.list_directory(""))
            except MCPToolError:
                raise MCPToolError(problem) from None
        if not entries:
            raise MCPToolError(problem)
        for entry in entries[:MAX_TREE_ENTRIES]:
            path = entry["path"]
            parts = path.split("/")
            if any(is_ignored(p) for p in parts):
                continue
            for i in range(1, len(parts)):               # make sure every parent folder exists
                self._dirs.add("/".join(parts[:i]))
            if entry["type"] == "dir":
                self._dirs.add(path)
            else:
                self._files[path] = entry

    def _children(self, directory: str) -> list[tuple[str, str]]:
        prefix = "" if directory == "." else directory + "/"
        names: dict[str, str] = {}
        for d in self._dirs:
            if d.startswith(prefix) and "/" not in d[len(prefix):]:
                names[d[len(prefix):]] = "dir"
        for f in self._files:
            if f.startswith(prefix) and "/" not in f[len(prefix):]:
                names[f[len(prefix):]] = "file"
        return sorted(names.items(), key=lambda kv: (kv[1] == "file", kv[0].lower()))

    async def _read(self, path: str) -> str:
        if path in self._cache:
            return self._cache[path]
        if path not in self._files:
            raise MCPToolError(f"Not a file: {path}")
        try:
            text = await self._repo.read_file(path)
        except MCPToolError:
            raise MCPToolError(f"Could not read file: {path}") from None
        if text.startswith("[binary"):
            raise MCPToolError(f"Binary file, not readable as text: {path}")
        if len(self._cache) >= MAX_CACHED_FILES:
            self._cache.pop(next(iter(self._cache)))
        self._cache[path] = text
        return text

    # ---------------------------------------------------------------- tools
    async def call_tool(self, name: str, arguments: dict | None = None) -> str:
        args = arguments or {}
        if name == "list_directory":
            return self._list_directory(_safe_rel(args.get("path", ".")))
        if name == "read_file":
            return await self._read_numbered(_safe_rel(args["path"]), args.get("start_line", 1), args.get("end_line"))
        if name == "search_code":
            return await self._search(str(args.get("query", "")), int(args.get("max_results", 50)))
        if name == "list_code_files":
            return self._list_code_files(int(args.get("limit", 10)))
        if name == "analyze_structure":
            return json.dumps(self._structure(int(args.get("max_depth", 3))), indent=2)
        raise MCPToolError(f"Tool '{name}' is not available for GitHub repositories")

    def _list_directory(self, directory: str) -> str:
        if directory != "." and directory not in self._dirs:
            raise MCPToolError(f"Not a directory: {directory}")
        lines = [f"[DIR]  {n}/" if k == "dir" else f"[FILE] {n}" for n, k in self._children(directory)]
        return "\n".join(lines) if lines else "(empty directory)"

    async def _read_numbered(self, path: str, start: int, end: int | None) -> str:
        lines = (await self._read(path)).splitlines()
        start = max(int(start or 1), 1)
        end = len(lines) if end is None else min(int(end), len(lines))
        numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(lines[start - 1:end], start=start))
        return numbered[:MAX_READ_CHARS] + ("\n... [truncated]" if len(numbered) > MAX_READ_CHARS else "")

    async def _search(self, query: str, limit: int) -> str:
        if not query.strip():
            raise MCPToolError("Search query is empty")
        candidates: list[str] = [p for p in self._files if query.lower() in p.lower()]
        try:
            reply = await self._client.call_tool("search_code", {"query": f"{query} repo:{self.owner}/{self.repo_name}"})
            candidates += [p for p in self._files if p in reply and p not in candidates]
        except MCPToolError:
            pass                                          # the path matches above still work
        hits: list[str] = []
        needle = query.lower()
        for path in candidates[:SEARCH_FILES_TO_SCAN]:
            try:
                text = await self._read(path)
            except MCPToolError:
                continue
            for number, line in enumerate(text.splitlines(), start=1):
                if needle in line.lower():
                    hits.append(f"{path}:{number}: {line.strip()[:200]}")
                    if len(hits) >= limit:
                        return "\n".join(hits)
        return "\n".join(hits) if hits else "No matches found"

    def _list_code_files(self, limit: int) -> str:
        found = [
            {"path": p, "lines": max(e["size"] // 35, 1), "is_test": _looks_like_test(p)}
            for p, e in self._files.items() if PurePosixPath(p).suffix.lower() in CODE_EXTENSIONS
        ]
        found.sort(key=lambda f: (f["is_test"], -f["lines"], f["path"]))
        return json.dumps(found[:max(1, min(limit, 50))], indent=2)

    def _structure(self, max_depth: int) -> dict:
        extensions: Counter = Counter()
        languages: Counter = Counter()
        key_files = []
        for path in self._files:
            ext = PurePosixPath(path).suffix.lower()
            extensions[ext or "(none)"] += 1
            if ext in LANGUAGES:
                languages[LANGUAGES[ext]] += 1
            if PurePosixPath(path).name in KEY_FILES:
                key_files.append(path)
        tree: list[str] = []

        def visit(directory: str, depth: int) -> None:
            for name, kind in self._children(directory):
                tree.append("  " * depth + (name + "/" if kind == "dir" else name))
                if kind == "dir" and depth + 1 < max(1, min(max_depth, 6)):
                    visit(name if directory == "." else f"{directory}/{name}", depth + 1)

        visit(".", 0)
        return {
            "name": self.repo_name,
            "total_files": len(self._files),
            "total_code_lines": None,                     # not counted for GitHub (would need every file)
            "languages": dict(languages.most_common()),
            "file_extensions": dict(extensions.most_common(15)),
            "key_files": key_files,
            "tree": tree,
        }

    # ------------------------------------------------------------ resources
    async def read_resource(self, uri: str) -> str:
        structure = self._structure(3)
        if uri == "repo://structure":
            return json.dumps(structure, indent=2)
        if uri == "repo://metadata":
            keys = ("name", "total_files", "total_code_lines", "languages", "key_files")
            meta = {"is_git_repository": True, "git_branch": None, **{k: structure[k] for k in keys}}
            return json.dumps(meta, indent=2)
        raise MCPToolError(f"Unknown resource: {uri}")

    # -------------------------------------------------------------- prompts
    async def get_prompt(self, name: str, arguments: dict | None = None) -> str:
        args = arguments or {}
        if name in ("explain_code", "review_code"):
            path = _safe_rel(args.get("file_path", ""))
            block = rp.code_block_text(path, await self._read_numbered(path, 1, None))
            if name == "review_code":
                return rp.review_text(block)
            return rp.explain_text(path, block, args.get("focus", ""))
        if name == "generate_docs":
            structure = self._structure(3)
            blocks = {}
            for key in rp.DOC_KEY_FILES:
                if key in structure["key_files"]:
                    try:
                        blocks[key] = rp.code_block_text(key, await self._read_numbered(key, 1, None))
                    except MCPToolError:
                        continue
            return rp.docs_text(structure, blocks, args.get("doc_type", "README"))
        raise MCPToolError(f"Unknown prompt: {name}")
