"""Step 8 service-layer tests (real MCP connection, no web server needed)."""
import asyncio

import pytest

from app.config import load_settings
from app.mcp_client.client import MCPClient
from app.services import repo_service as svc
from app.services.chat_context import build_chat_context, extract_keywords, mentioned_paths


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def settings(monkeypatch, sample_repo):
    monkeypatch.setenv("ALLOWED_REPO_ROOT", str(sample_repo.parent))
    return load_settings()


def with_client(repo, fn):
    async def go():
        async with svc.open_repo(str(repo)) as client:
            return await fn(client)
    return run(go())


# ------------------------------------------------------------ access control
def test_resolve_repo_accepts_folder_inside_root(settings, sample_repo):
    assert svc.resolve_repo(settings, str(sample_repo)) == str(sample_repo.resolve())


def test_resolve_repo_rejects_outside_missing_and_traversal(settings, sample_repo, tmp_path_factory):
    outside = tmp_path_factory.mktemp("elsewhere")
    for bad in (str(outside), str(sample_repo.parent / "nope"), str(sample_repo / ".." / ".." / "..")):
        with pytest.raises(svc.RepoAccessError):
            svc.resolve_repo(settings, bad)


def test_resolve_repo_error_is_the_same_for_missing_and_forbidden(settings, sample_repo, tmp_path_factory):
    outside = tmp_path_factory.mktemp("elsewhere")
    messages = set()
    for bad in (str(outside), str(sample_repo.parent / "nope")):
        with pytest.raises(svc.RepoAccessError) as err:
            svc.resolve_repo(settings, bad)
        messages.add(str(err.value))
    assert len(messages) == 1                         # reveals nothing about what exists


def test_resolve_repo_without_configured_root(monkeypatch, sample_repo):
    monkeypatch.delenv("ALLOWED_REPO_ROOT", raising=False)
    with pytest.raises(svc.RepoAccessError, match="ALLOWED_REPO_ROOT"):
        svc.resolve_repo(load_settings(), str(sample_repo))


def test_list_projects(settings, sample_repo):
    (sample_repo.parent / ".hidden").mkdir()
    (sample_repo.parent / "node_modules").mkdir()
    (sample_repo.parent / "a-file.txt").write_text("x")
    names = [p["name"] for p in svc.list_projects(settings)]
    assert names == ["demo-repo"]


def test_list_projects_empty_when_not_configured(monkeypatch):
    monkeypatch.delenv("ALLOWED_REPO_ROOT", raising=False)
    assert svc.list_projects(load_settings()) == []


# ------------------------------------------------------------ explorer + viewer
def test_repo_summary_has_metadata_and_tree(sample_repo):
    data = with_client(sample_repo, svc.repo_summary)
    assert data["name"] == "demo-repo" and data["languages"]["Python"] == 1
    assert "src/" in data["tree"] and "file_extensions" in data


def test_list_dir_root_and_nested(sample_repo):
    root = with_client(sample_repo, lambda c: svc.list_dir(c, "."))
    assert {"name": "src", "type": "dir", "path": "src"} in root
    assert {"name": "README.md", "type": "file", "path": "README.md"} in root
    assert not any(e["name"] == "node_modules" for e in root)
    nested = with_client(sample_repo, lambda c: svc.list_dir(c, "src"))
    assert {"name": "app.py", "type": "file", "path": "src/app.py"} in nested


def test_list_dir_blocks_escape(sample_repo):
    from app.mcp_client.client import MCPToolError
    with pytest.raises(MCPToolError):
        with_client(sample_repo, lambda c: svc.list_dir(c, ".."))


def test_read_file_for_ui_strips_numbers_and_detects_language(sample_repo):
    data = with_client(sample_repo, lambda c: svc.read_file_for_ui(c, "src/app.py"))
    assert data["content"].startswith("def add(a, b):")        # no "1: " prefix
    assert data["language"] == "Python" and data["line_count"] >= 6 and data["truncated"] is False


def test_strip_line_numbers_only_removes_the_prefix_we_added():
    assert svc.strip_line_numbers("1: x = 1\n2: \n3: 10: keep") == "x = 1\n\n10: keep"


# ------------------------------------------------------------ chat context
def test_extract_keywords_prefers_identifiers_and_drops_filler():
    kws = extract_keywords("Where is the divide_numbers function used in the project?")
    assert kws[0] == "divide_numbers" and "the" not in kws and "function" not in kws


def test_extract_keywords_limit_and_dedupe():
    kws = extract_keywords("alpha alpha beta gamma delta epsilon zeta", limit=3)
    assert len(kws) == 3 and len(set(k.lower() for k in kws)) == 3


def test_mentioned_paths():
    assert mentioned_paths("What does src/app.py do? and README.md") == ["src/app.py", "README.md"]


def test_chat_context_finds_relevant_file_and_cites_it(sample_repo):
    ctx, sources = with_client(sample_repo, lambda c: build_chat_context(c, "How does divide handle zero?"))
    assert "src/app.py" in sources
    assert "def divide(a, b):" in ctx and "src/app.py:5:" in ctx          # hit line + numbered code
    assert "node_modules" not in ctx


def test_chat_context_reads_a_named_file_even_without_keyword_hits(sample_repo):
    ctx, sources = with_client(sample_repo, lambda c: build_chat_context(c, "Summarise README.md"))
    assert sources[0] == "README.md" and "A tiny demo project." in ctx


def test_chat_context_ignores_missing_and_escaping_file_names(sample_repo):
    ctx, sources = with_client(
        sample_repo, lambda c: build_chat_context(c, "show ../secret.txt and ghost.py"))
    assert sources == [] and "outside the repo" not in ctx


def test_chat_context_is_capped(sample_repo):
    (sample_repo / "big.py").write_text("\n".join(f"value_{i} = 'divide'" for i in range(5000)))
    ctx, _ = with_client(sample_repo, lambda c: build_chat_context(c, "divide"))
    assert len(ctx) <= 9100


# ------------------------------------------------------------ GitHub references
def test_resolve_repo_normalises_github_references(monkeypatch, settings):
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "ghp_realtoken123")
    cfg = load_settings()
    assert svc.resolve_repo(cfg, "github:octocat/Hello-World") == "github:octocat/Hello-World"
    assert svc.resolve_repo(cfg, "github:https://github.com/octocat/Hello-World.git") == "github:octocat/Hello-World"
    assert svc.repo_label("github:octocat/Hello-World") == "Hello-World"


def test_resolve_repo_github_needs_token_and_a_valid_name(monkeypatch, settings):
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "")
    with pytest.raises(svc.RepoAccessError, match="GITHUB_PERSONAL_ACCESS_TOKEN"):
        svc.resolve_repo(load_settings(), "github:octocat/Hello-World")
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "ghp_realtoken123")
    for bad in ("github:justonename", "github:a/b/c", "github:../etc", "github:"):
        with pytest.raises(svc.RepoAccessError):
            svc.resolve_repo(load_settings(), bad)
