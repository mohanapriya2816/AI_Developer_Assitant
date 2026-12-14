"""Pure, read-only repository helpers (no MCP code here, so they are easy to test).

Safety rules enforced in this file:
  * every path is resolved relative to one repository root
  * paths that escape the root (../ tricks, absolute paths, symlinks) are rejected
  * nothing here ever writes, renames or deletes a file
"""
import fnmatch
import json
import os
from collections import Counter
from pathlib import Path

IGNORED_DIRS = {
    ".git", "node_modules", ".venv", "venv", "env", "__pycache__", "dist", "build",
    ".idea", ".vscode", ".next", ".pytest_cache", ".mypy_cache", "target", ".gradle",
}


def is_ignored(name: str) -> bool:
    """Folders we never scan. Also catches names like .venv312 or venv-old."""
    lowered = name.lower()
    return name in IGNORED_DIRS or lowered.startswith((".venv", "venv")) or lowered == "site-packages"


MAX_READ_CHARS = 200_000
MAX_FILE_BYTES = 1_000_000          # files bigger than this are skipped by search
MAX_SEARCH_RESULTS = 100

LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript (React)", ".ts": "TypeScript",
    ".tsx": "TypeScript (React)", ".java": "Java", ".c": "C", ".cpp": "C++", ".h": "C/C++ header",
    ".cs": "C#", ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".php": "PHP", ".html": "HTML",
    ".css": "CSS", ".json": "JSON", ".md": "Markdown", ".yml": "YAML", ".yaml": "YAML",
    ".sql": "SQL", ".sh": "Shell", ".kt": "Kotlin", ".swift": "Swift", ".ino": "Arduino",
}
KEY_FILES = {
    "README.md", "readme.md", "package.json", "requirements.txt", "pyproject.toml", "setup.py",
    "Dockerfile", "docker-compose.yml", "pom.xml", "build.gradle", "go.mod", "Cargo.toml",
    ".env.example", "Makefile", "index.html", "main.py", "app.py", "index.js", "server.js",
}


class RepoError(Exception):
    """Raised for any invalid request (bad path, not a file, etc.)."""


def resolve_root(root: str) -> Path:
    path = Path(root).expanduser().resolve()
    if not path.is_dir():
        raise RepoError(f"Repository folder does not exist: {root}")
    return path


def safe_path(root: Path, relative: str = ".") -> Path:
    """Resolve `relative` inside `root`, refusing anything that points outside it."""
    if "\x00" in relative:
        raise RepoError("Invalid path")
    candidate = Path(relative)
    if candidate.is_absolute():
        raise RepoError("Absolute paths are not allowed; use a path relative to the repository")
    resolved = (root / candidate).resolve()      # follows symlinks
    if resolved != root and root not in resolved.parents:
        raise RepoError("Path is outside the repository")
    return resolved


def _is_binary(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return b"\x00" in f.read(1024)
    except OSError:
        return True


def _walk(root: Path):
    """Yield (relative_path, absolute_path) for every non-ignored file."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not is_ignored(d))
        for name in sorted(filenames):
            abs_path = Path(dirpath) / name
            yield abs_path.relative_to(root).as_posix(), abs_path


def list_directory(root: Path, relative: str = ".") -> str:
    target = safe_path(root, relative)
    if not target.is_dir():
        raise RepoError(f"Not a directory: {relative}")
    lines = []
    for entry in sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
        if is_ignored(entry.name):
            continue
        lines.append(f"[DIR]  {entry.name}/" if entry.is_dir() else f"[FILE] {entry.name}")
    return "\n".join(lines) if lines else "(empty directory)"


def read_file(root: Path, relative: str, start_line: int = 1, end_line: int | None = None) -> str:
    target = safe_path(root, relative)
    if not target.is_file():
        raise RepoError(f"Not a file: {relative}")
    if _is_binary(target):
        raise RepoError(f"Binary file, not readable as text: {relative}")
    text = target.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    start = max(start_line, 1)
    end = len(lines) if end_line is None else min(end_line, len(lines))
    chosen = lines[start - 1:end]
    numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(chosen, start=start))
    if len(numbered) > MAX_READ_CHARS:
        numbered = numbered[:MAX_READ_CHARS] + "\n... [truncated]"
    return numbered


def search_code(root: Path, query: str, file_glob: str = "*", max_results: int = 50) -> str:
    if not query.strip():
        raise RepoError("Search query is empty")
    limit = max(1, min(max_results, MAX_SEARCH_RESULTS))
    needle = query.lower()
    hits: list[str] = []
    for rel, abs_path in _walk(root):
        if not fnmatch.fnmatch(rel, file_glob) and not fnmatch.fnmatch(Path(rel).name, file_glob):
            continue
        try:
            if abs_path.stat().st_size > MAX_FILE_BYTES or _is_binary(abs_path):
                continue
            with abs_path.open("r", encoding="utf-8", errors="replace") as f:
                for number, line in enumerate(f, start=1):
                    if needle in line.lower():
                        hits.append(f"{rel}:{number}: {line.strip()[:200]}")
                        if len(hits) >= limit:
                            return "\n".join(hits) + f"\n... stopped at {limit} results"
        except OSError:
            continue
    return "\n".join(hits) if hits else "No matches found"


def _tree(root: Path, max_depth: int) -> list[str]:
    lines: list[str] = []

    def visit(directory: Path, depth: int) -> None:
        entries = sorted(
            (e for e in directory.iterdir() if not is_ignored(e.name)),
            key=lambda p: (p.is_file(), p.name.lower()),
        )
        for entry in entries:
            indent = "  " * depth
            if entry.is_dir():
                lines.append(f"{indent}{entry.name}/")
                if depth + 1 < max_depth:
                    visit(entry, depth + 1)
            else:
                lines.append(f"{indent}{entry.name}")

    visit(root, 0)
    return lines


CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".c", ".cpp", ".h", ".cs", ".go", ".rs",
    ".rb", ".php", ".kt", ".swift", ".ino", ".sh", ".sql",
}


def _looks_like_test(rel: str) -> bool:
    low = rel.lower()
    name = Path(low).name
    return ("test" in Path(low).parts or "tests" in Path(low).parts or name.startswith("test_")
            or name.endswith(("_test.py", ".test.js", ".test.ts", ".spec.js", ".spec.ts")))


def list_code_files(root: Path, limit: int = 10) -> str:
    """JSON list of the most substantial source files (non-test files first, biggest first)."""
    limit = max(1, min(limit, 50))
    found = []
    for rel, abs_path in _walk(root):
        if Path(rel).suffix.lower() not in CODE_EXTENSIONS:
            continue
        try:
            if abs_path.stat().st_size > MAX_FILE_BYTES or _is_binary(abs_path):
                continue
            with abs_path.open("r", encoding="utf-8", errors="replace") as f:
                lines = sum(1 for _ in f)
        except OSError:
            continue
        if lines:
            found.append({"path": rel, "lines": lines, "is_test": _looks_like_test(rel)})
    found.sort(key=lambda f: (f["is_test"], -f["lines"], f["path"]))
    return json.dumps(found[:limit], indent=2)


def _git_branch(root: Path) -> str | None:
    """Current branch read from .git/HEAD. Never reads .git/config (it can contain tokens)."""
    head = root / ".git" / "HEAD"
    try:
        content = head.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return content.removeprefix("ref: refs/heads/") if content.startswith("ref:") else content[:12]


def repo_metadata(root: Path) -> str:
    """Small JSON summary used as the 'repo://metadata' MCP resource."""
    summary = json.loads(analyze_structure(root, max_depth=1))
    return json.dumps(
        {
            "name": summary["name"],
            "is_git_repository": (root / ".git").exists(),
            "git_branch": _git_branch(root),
            "total_files": summary["total_files"],
            "total_code_lines": summary["total_code_lines"],
            "languages": summary["languages"],
            "key_files": summary["key_files"],
        },
        indent=2,
    )


def analyze_structure(root: Path, max_depth: int = 3) -> str:
    """Return a JSON summary: totals, languages, key files and a folder tree."""
    extensions: Counter = Counter()
    total_files = total_lines = 0
    key_found: list[str] = []
    for rel, abs_path in _walk(root):
        total_files += 1
        ext = Path(rel).suffix.lower()
        extensions[ext or "(none)"] += 1
        if Path(rel).name in KEY_FILES:
            key_found.append(rel)
        if ext in LANGUAGES:
            try:
                if abs_path.stat().st_size <= MAX_FILE_BYTES and not _is_binary(abs_path):
                    with abs_path.open("r", encoding="utf-8", errors="replace") as f:
                        total_lines += sum(1 for _ in f)
            except OSError:
                pass
    languages = Counter()
    for ext, count in extensions.items():
        if ext in LANGUAGES:
            languages[LANGUAGES[ext]] += count
    summary = {
        "name": root.name,
        "total_files": total_files,
        "total_code_lines": total_lines,
        "languages": dict(languages.most_common()),
        "file_extensions": dict(extensions.most_common(15)),
        "key_files": key_found,
        "tree": _tree(root, max(1, min(max_depth, 6))),
    }
    return json.dumps(summary, indent=2)
