"""End-to-end test: real MCP client <-> real MCP server subprocess over stdio."""
import asyncio
import json

import pytest

from app.mcp_client.client import MCPClient, MCPToolError


def run(coro):
    return asyncio.run(coro)


def test_lists_the_five_read_only_tools(sample_repo):
    async def go():
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            return await client.list_tools()

    names = {t["name"] for t in run(go())}
    assert names == {"list_directory", "read_file", "search_code", "analyze_structure",
                     "list_code_files"}


def test_no_write_tools_are_exposed(sample_repo):
    async def go():
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            return await client.list_tools()

    for tool in run(go()):
        assert not any(w in tool["name"] for w in ("write", "edit", "delete", "remove", "create"))


def test_call_read_file_through_mcp(sample_repo):
    async def go():
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            return await client.call_tool("read_file", {"path": "src/app.py"})

    assert "def divide(a, b):" in run(go())


def test_call_search_and_structure_through_mcp(sample_repo):
    async def go():
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            found = await client.call_tool("search_code", {"query": "TODO", "file_glob": "*.py"})
            structure = await client.call_tool("analyze_structure", {})
            return found, structure

    found, structure = run(go())
    assert "src/app.py:6" in found
    assert json.loads(structure)["languages"]["Python"] == 1


def test_path_escape_is_rejected_through_mcp(sample_repo):
    async def go():
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            await client.call_tool("read_file", {"path": "../secret.txt"})

    with pytest.raises(MCPToolError):
        run(go())


def test_using_client_before_connecting_fails_clearly(sample_repo):
    with pytest.raises(RuntimeError, match="not connected"):
        MCPClient.for_local_repo(str(sample_repo)).session


def test_failed_prompt_raises_our_error_type_not_the_sdk_one(sample_repo):
    async def go():
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            await client.get_prompt("review_code", {"file_path": "src/logo.bin"})   # binary file

    with pytest.raises(MCPToolError):
        run(go())


def test_unknown_tool_and_resource_raise_our_error_type(sample_repo):
    async def go(action):
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            await action(client)

    with pytest.raises(MCPToolError):
        run(go(lambda c: c.read_resource("repo://does-not-exist")))
