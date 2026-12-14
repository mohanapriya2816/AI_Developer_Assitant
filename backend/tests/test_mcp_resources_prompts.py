"""Step 4 tests: MCP resources and prompts, first as plain functions, then over real MCP."""
import asyncio
import json

import pytest

from app.mcp_client.client import MCPClient
from app.mcp_server import repo_prompts as rp
from app.mcp_server import repo_tools as rt


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- plain functions
def test_metadata_has_expected_fields(sample_repo):
    data = json.loads(rt.repo_metadata(sample_repo))
    assert data["name"] == "demo-repo"
    assert data["is_git_repository"] is False
    assert data["languages"]["Python"] == 1
    assert "README.md" in data["key_files"]


def test_git_branch_is_read_but_config_is_never_exposed(sample_repo):
    git = sample_repo / ".git"
    git.mkdir()
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    (git / "config").write_text("[remote]\nurl = https://user:ghp_SECRET@github.com/x/y.git\n")
    meta = rt.repo_metadata(sample_repo)
    assert json.loads(meta)["git_branch"] == "main"
    assert "ghp_SECRET" not in meta
    assert "ghp_SECRET" not in rt.analyze_structure(sample_repo)


def test_explain_prompt_contains_the_code(sample_repo):
    text = rp.explain_code_prompt(sample_repo, "src/app.py", focus="divide")
    assert "`divide`" in text
    assert "def divide(a, b):" in text


def test_review_prompt_asks_for_severity_and_contains_code(sample_repo):
    text = rp.review_code_prompt(sample_repo, "src/app.py")
    assert "severity" in text
    assert "return a / b" in text


def test_docs_prompt_includes_structure_and_key_files(sample_repo):
    text = rp.generate_docs_prompt(sample_repo, "README")
    assert "demo-repo" in text
    assert "requirements.txt" in text
    assert "flask" in text          # contents of requirements.txt
    assert "node_modules" not in text


def test_prompt_for_missing_file_raises(sample_repo):
    with pytest.raises(rt.RepoError):
        rp.explain_code_prompt(sample_repo, "nope.py")


def test_prompts_cannot_read_outside_repo(sample_repo):
    with pytest.raises(rt.RepoError):
        rp.review_code_prompt(sample_repo, "../secret.txt")


# ---------------------------------------------------------------- over real MCP
def test_resources_listed_and_readable_over_mcp(sample_repo):
    async def go():
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            listed = await client.list_resources()
            meta = await client.read_resource("repo://metadata")
            structure = await client.read_resource("repo://structure")
            return listed, meta, structure

    listed, meta, structure = run(go())
    assert {r["uri"] for r in listed} == {"repo://metadata", "repo://structure"}
    assert json.loads(meta)["name"] == "demo-repo"
    assert "src/" in json.loads(structure)["tree"]


def test_prompts_listed_and_rendered_over_mcp(sample_repo):
    async def go():
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            listed = await client.list_prompts()
            explain = await client.get_prompt("explain_code", {"file_path": "src/app.py"})
            review = await client.get_prompt("review_code", {"file_path": "src/app.py"})
            docs = await client.get_prompt("generate_docs", {})
            return listed, explain, review, docs

    listed, explain, review, docs = run(go())
    assert {p["name"] for p in listed} == {"explain_code", "review_code", "generate_docs"}
    by_name = {p["name"]: p for p in listed}
    assert {"name": "file_path", "required": True} in by_name["review_code"]["arguments"]
    assert "def add(a, b):" in explain
    assert "severity" in review
    assert "demo-repo" in docs
