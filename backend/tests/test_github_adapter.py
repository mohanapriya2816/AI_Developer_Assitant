"""The GitHub adapter must behave like the local repo server, using only read tools."""
import asyncio
import json

import pytest

from app.mcp_client.client import MCPToolError
from app.mcp_client.github_adapter import GitHubAdapter, parse_entries

FILES = {
    "README.md": "# Demo\nA demo.\n",
    "app.py": "import os\nPASSWORD = 'x'\n\ndef main():\n    print('hi')\n",
    "src/util.py": "def helper():\n    return 1\n",
    "tests/test_app.py": "def test_x():\n    assert True\n",
    "node_modules/pkg/index.js": "ignored",
    "logo.png": "[binary]",
}


class FakeGitHub:
    """Stands in for GitHub's MCP client. Records every tool it is asked to run."""

    def __init__(self, tree_text: str):
        self.tree_text, self.calls = tree_text, []

    async def call_tool(self, name, arguments=None):
        self.calls.append(name)
        args = arguments or {}
        if name == "get_repository_tree":
            return self.tree_text
        if name == "get_file_contents":
            path = args.get("path", "")
            if path in FILES:
                return FILES[path]
            raise MCPToolError("not found")
        if name == "search_code":
            return json.dumps({"items": [{"path": "app.py"}]})
        raise MCPToolError("unexpected tool " + name)


def json_tree():
    return json.dumps({"sha": "1", "tree": [
        {"path": p, "type": "blob", "size": len(t)} for p, t in FILES.items()
    ] + [{"path": "src", "type": "tree"}, {"path": "tests", "type": "tree"}], "truncated": False})


def text_tree():
    return "\n".join(FILES)


def run(coro):
    return asyncio.run(coro)


async def opened(tree_text):
    fake = FakeGitHub(tree_text)
    adapter = GitHubAdapter("token", "me", "demo", client=fake)
    await adapter.__aenter__()
    return adapter, fake


def test_parse_entries_json_and_text_and_directory_listing():
    assert [e["path"] for e in parse_entries(json_tree())][:2] == ["README.md", "app.py"]
    assert parse_entries("a.py\nsrc/b.py")[1]["path"] == "src/b.py"
    listing = json.dumps([{"name": "src", "path": "src", "type": "dir"}, {"name": "a.py", "path": "a.py", "type": "file", "size": 5}])
    kinds = {e["path"]: e["type"] for e in parse_entries(listing)}
    assert kinds == {"src": "dir", "a.py": "file"}
    assert parse_entries("") == []


@pytest.mark.parametrize("tree", [json_tree, text_tree])
def test_list_directory_hides_ignored_and_puts_folders_first(tree):
    async def go():
        adapter, _ = await opened(tree())
        root = await adapter.call_tool("list_directory", {"path": "."})
        assert root.splitlines()[0].startswith("[DIR]")
        assert "node_modules" not in root
        assert "[FILE] app.py" in root
        assert "[FILE] util.py" in await adapter.call_tool("list_directory", {"path": "src"})
    run(go())


def test_read_file_is_numbered_and_cached():
    async def go():
        adapter, fake = await opened(json_tree())
        out = await adapter.call_tool("read_file", {"path": "app.py", "start_line": 2, "end_line": 3})
        assert out == "2: PASSWORD = 'x'\n3: "
        await adapter.call_tool("read_file", {"path": "app.py"})
        assert fake.calls.count("get_file_contents") == 1
    run(go())


@pytest.mark.parametrize("bad", ["../secret", "/etc/passwd", "src/../../x", "missing.py"])
def test_read_file_rejects_bad_paths(bad):
    async def go():
        adapter, _ = await opened(json_tree())
        with pytest.raises(MCPToolError):
            await adapter.call_tool("read_file", {"path": bad})
    run(go())


def test_resources_match_what_the_services_expect():
    async def go():
        adapter, _ = await opened(json_tree())
        meta = json.loads(await adapter.read_resource("repo://metadata"))
        assert meta["name"] == "demo" and meta["total_files"] == 5     # node_modules skipped
        assert meta["total_code_lines"] is None
        assert "README.md" in meta["key_files"] and "Python" in meta["languages"]
        structure = json.loads(await adapter.read_resource("repo://structure"))
        assert "src/" in structure["tree"] and "file_extensions" in structure
    run(go())


def test_code_files_exclude_non_code_and_put_tests_last():
    async def go():
        adapter, _ = await opened(json_tree())
        listed = json.loads(await adapter.call_tool("list_code_files", {"limit": 10}))
        paths = [f["path"] for f in listed]
        assert "logo.png" not in paths and "README.md" not in paths
        assert paths[-1] == "tests/test_app.py"
    run(go())


def test_search_finds_lines_in_files_github_reports():
    async def go():
        adapter, _ = await opened(json_tree())
        out = await adapter.call_tool("search_code", {"query": "password"})
        assert out == "app.py:2: PASSWORD = 'x'"
        assert await adapter.call_tool("search_code", {"query": "zzz_nothing"}) == "No matches found"
    run(go())


def test_prompts_embed_the_file_and_use_only_read_tools():
    async def go():
        adapter, fake = await opened(json_tree())
        review = await adapter.get_prompt("review_code", {"file_path": "app.py"})
        assert "PASSWORD = 'x'" in review and "File: app.py" in review
        explain = await adapter.get_prompt("explain_code", {"file_path": "app.py", "focus": "main"})
        assert "`main`" in explain
        docs = await adapter.get_prompt("generate_docs", {"doc_type": "README"})
        assert "A demo." in docs and "demo" in docs
        assert set(fake.calls) <= {"get_repository_tree", "get_file_contents", "search_code"}
        with pytest.raises(MCPToolError):
            await adapter.call_tool("create_or_update_file", {})
    run(go())


def test_unreadable_repository_gives_a_clear_error():
    async def go():
        with pytest.raises(MCPToolError) as info:
            await opened("")
        assert "Check the name" in str(info.value)
    run(go())
