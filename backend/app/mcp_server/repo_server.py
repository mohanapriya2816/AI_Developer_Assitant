"""A read-only MCP server that exposes ONE repository folder.

Run by the backend as a subprocess over stdio:
    python -m app.mcp_server.repo_server /path/to/repo

It offers:
  * tools     - list_directory, read_file, search_code, analyze_structure, list_code_files
  * resources - repo://metadata, repo://structure
  * prompts   - explain_code, review_code, generate_docs
There is deliberately no tool that writes, edits or deletes files.
"""
import sys

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from app.mcp_server import repo_prompts as rp
from app.mcp_server import repo_tools as rt

if len(sys.argv) < 2:
    sys.exit("usage: python -m app.mcp_server.repo_server <repository_path>")

ROOT = rt.resolve_root(sys.argv[1])

server = MCPServer(
    name="repo-analyzer",
    instructions="Read-only tools for exploring a single source-code repository.",
)

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False)


@server.tool(description="List the files and folders inside a directory of the repository.",
             annotations=READ_ONLY)
def list_directory(path: str = ".") -> str:
    return rt.list_directory(ROOT, path)


@server.tool(description="Read a text file. Lines are numbered. Optionally give start_line and end_line.",
             annotations=READ_ONLY)
def read_file(path: str, start_line: int = 1, end_line: int | None = None) -> str:
    return rt.read_file(ROOT, path, start_line, end_line)


@server.tool(description="Search all text files for a case-insensitive string. "
                         "Returns 'file:line: text'. file_glob can limit files, e.g. '*.py'.",
             annotations=READ_ONLY)
def search_code(query: str, file_glob: str = "*", max_results: int = 50) -> str:
    return rt.search_code(ROOT, query, file_glob, max_results)


@server.tool(description="Summarize the repository: file counts, languages, key files and a folder tree (JSON).",
             annotations=READ_ONLY)
def analyze_structure(max_depth: int = 3) -> str:
    return rt.analyze_structure(ROOT, max_depth)


@server.tool(description="List the most substantial source-code files (JSON: path, lines, is_test). "
                         "Used to decide which files to review.",
             annotations=READ_ONLY)
def list_code_files(limit: int = 10) -> str:
    return rt.list_code_files(ROOT, limit)


# ---------------------------------------------------------------- resources
@server.resource("repo://metadata", name="repository-metadata", mime_type="application/json",
                 description="Name, git branch, file counts, languages and key files.")
def metadata_resource() -> str:
    return rt.repo_metadata(ROOT)


@server.resource("repo://structure", name="project-structure", mime_type="application/json",
                 description="Full project summary including the folder tree.")
def structure_resource() -> str:
    return rt.analyze_structure(ROOT, 4)


# ------------------------------------------------------------------ prompts
@server.prompt(name="explain_code",
               description="Explain a file, or one function/class in it, in plain language.")
def explain_code(file_path: str, focus: str = "") -> str:
    return rp.explain_code_prompt(ROOT, file_path, focus)


@server.prompt(name="review_code",
               description="Review a file for bugs, security, quality and performance issues.")
def review_code(file_path: str) -> str:
    return rp.review_code_prompt(ROOT, file_path)


@server.prompt(name="generate_docs",
               description="Write project documentation (default: a README) from the repository.")
def generate_docs(doc_type: str = "README") -> str:
    return rp.generate_docs_prompt(ROOT, doc_type)


if __name__ == "__main__":
    server.run(transport="stdio")
