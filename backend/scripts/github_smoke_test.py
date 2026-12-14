"""Live check of the GitHub MCP connection. Run from the backend folder:

    python scripts/github_smoke_test.py octocat/Hello-World

It reads GITHUB_PERSONAL_ACCESS_TOKEN from backend/.env, connects to GitHub's MCP server,
lists the read-only tools, then reads the repository's README. The token is never printed.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings                                    # noqa: E402
from app.mcp_client.client import MCPToolError                          # noqa: E402
from app.mcp_client.github import GitHubRepo, github_client            # noqa: E402


async def main(reference: str) -> None:
    token = get_settings().github_token
    if not token:
        sys.exit("No token: set GITHUB_PERSONAL_ACCESS_TOKEN in backend/.env first.")
    async with github_client(token) as client:
        tools = await client.list_tools()
        print("Read-only tools available:", ", ".join(sorted(t["name"] for t in tools)))
        repo = GitHubRepo.from_reference(client, reference)
        print(f"\nBranches of {repo.full_name}:")
        print((await repo.list_branches())[:500])
        for name in ("README.md", "README", "readme.md", "README.rst", "README.txt"):
            try:
                text = await repo.read_file(name)
            except MCPToolError:
                continue                      # this repo uses a different README name
            print(f"\n{name} (first 600 characters):")
            print(text[:600])
            break
        else:
            print("\nNo README found; root folder listing instead:")
            print((await repo.list_directory(""))[:600])
        print("\nFolder tree sample (first 700 characters; used to build the GitHub reader next):")
        print((await repo.get_tree())[:700])
    print("\nOK: GitHub MCP connection works.")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "octocat/Hello-World"))
