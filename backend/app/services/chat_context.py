"""Collects the repository material the AI chat answers from.

How it works (simple keyword retrieval, no database):
  1. pick keywords from the question
  2. search the code for each keyword through MCP
  3. read the beginning of the 2 files with the most hits (plus any file the user named)
The result is plain text that is handed to the LLM, together with the list of files used.
"""
import json
import re
from collections import Counter

from app.mcp_client.client import MCPClient, MCPToolError

STOPWORDS = {
    "the", "and", "for", "are", "how", "what", "where", "why", "when", "which", "who", "does",
    "this", "that", "with", "from", "into", "about", "file", "files", "code", "function", "class",
    "explain", "show", "tell", "can", "could", "would", "should", "there", "here", "used", "use",
    "work", "works", "project", "repo", "repository", "please", "you", "your", "its", "any", "all",
}
MAX_KEYWORDS = 4
MAX_HIT_LINES = 40
FILES_TO_READ = 2
LINES_PER_FILE = 120
MAX_CONTEXT_CHARS = 9000


def extract_keywords(question: str, limit: int = MAX_KEYWORDS) -> list[str]:
    seen: list[str] = []
    for word in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", question):
        low = word.lower()
        if low not in STOPWORDS and low not in (w.lower() for w in seen):
            seen.append(word)
    # identifiers (snake_case / camelCase) are the most specific, so try them first
    seen.sort(key=lambda w: 0 if ("_" in w or w != w.lower() and w != w.capitalize()) else 1)
    return seen[:limit]


def mentioned_paths(question: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"[\w./-]+\.\w{1,5}", question)))[:3]


async def build_chat_context(client: MCPClient, question: str) -> tuple[str, list[str]]:
    """Return (context_text, files_used)."""
    parts: list[str] = []
    metadata = json.loads(await client.read_resource("repo://metadata"))
    parts.append("Project: " + json.dumps(
        {k: metadata[k] for k in ("name", "languages", "key_files")}, indent=None))

    hit_lines: list[str] = []
    files_by_hits: Counter = Counter()
    for keyword in extract_keywords(question):
        try:
            result = await client.call_tool("search_code", {"query": keyword, "max_results": 15})
        except MCPToolError:
            continue
        if result.startswith("No matches"):
            continue
        for line in result.splitlines():
            if re.match(r"^[^:\s][^:]*:\d+: ", line):
                files_by_hits[line.split(":", 1)[0]] += 1
                if len(hit_lines) < MAX_HIT_LINES:
                    hit_lines.append(line)
    if hit_lines:
        parts.append("Search matches (file:line: text):\n" + "\n".join(hit_lines))

    to_read = [p for p, _ in files_by_hits.most_common(FILES_TO_READ)]
    for path in mentioned_paths(question):          # a file the user named goes first
        if path not in to_read:
            to_read.insert(0, path)
    files_used: list[str] = []
    for path in to_read[: FILES_TO_READ + 1]:
        try:
            code = await client.call_tool(
                "read_file", {"path": path, "start_line": 1, "end_line": LINES_PER_FILE})
        except MCPToolError:
            continue                                # named file does not exist: just skip it
        parts.append(f"File {path} (numbered lines):\n{code}")
        files_used.append(path)

    context = "\n\n".join(parts)
    if len(context) > MAX_CONTEXT_CHARS:
        context = context[:MAX_CONTEXT_CHARS] + "\n... [context truncated]"
    return context, files_used
