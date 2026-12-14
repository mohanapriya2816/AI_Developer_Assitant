"""Text builders for the MCP prompts (explain code, review code, generate docs).

An MCP prompt is a reusable, parameterised instruction. The client asks the server for
the finished text and then sends it to the LLM. The prompts embed the real file
contents, so the LLM can answer without extra tool calls.
"""
import json
from pathlib import Path

from app.mcp_server import repo_tools as rt

MAX_CODE_CHARS = 30_000     # keep prompts small enough for the LLM context window
DOC_KEY_FILES = ("README.md", "readme.md", "requirements.txt", "package.json", "pyproject.toml")


def code_block_text(path: str, code: str) -> str:
    if len(code) > MAX_CODE_CHARS:
        code = code[:MAX_CODE_CHARS] + "\n... [file truncated for the prompt]"
    return f"File: {path}\n```\n{code}\n```"


def _code_block(root: Path, path: str) -> str:
    return code_block_text(path, rt.read_file(root, path))


def explain_code_prompt(root: Path, path: str, focus: str = "") -> str:
    return explain_text(path, _code_block(root, path), focus)


def explain_text(path: str, block: str, focus: str = "") -> str:
    target = f"Focus on this function or class: `{focus}`." if focus.strip() else \
        "Explain the whole file, then each function and class."
    return (
        "You are a patient senior engineer explaining code to a student.\n"
        f"{target}\n\n"
        "Cover: (1) what the code does in plain language, (2) how it works step by step, "
        "(3) the inputs and outputs of each function, (4) anything surprising or easy to misuse.\n"
        "Only describe what is in the code below. Do not invent behaviour.\n\n"
        f"{block}"
    )


def review_code_prompt(root: Path, path: str) -> str:
    return review_text(_code_block(root, path))


def review_text(block: str) -> str:
    return (
        "You are a careful code reviewer. Review the file below.\n"
        "Look for: bugs and edge cases, security problems, error handling gaps, "
        "performance issues, readability and naming, duplicated logic, missing tests.\n"
        "For every finding give: severity (high/medium/low), the line number(s), a short "
        "explanation, and a concrete suggested fix described in words. "
        "Do not rewrite the whole file. Do not report style nitpicks as high severity. "
        "If the code is fine in an area, say so.\n\n"
        f"{block}"
    )


def generate_docs_prompt(root: Path, doc_type: str = "README") -> str:
    structure = json.loads(rt.analyze_structure(root, max_depth=3))
    key_texts = {}
    for name in DOC_KEY_FILES:
        if name in structure["key_files"]:
            key_texts[name] = _code_block(root, name)
    return docs_text(structure, key_texts, doc_type)


def docs_text(structure: dict, key_blocks: dict, doc_type: str = "README") -> str:
    parts = [
        f"You are a technical writer. Write a {doc_type} for the project below.",
        "Use only facts visible in the material provided. If something is unknown "
        "(for example how to run it), say so instead of guessing.",
        "A README should include: title and one-line summary, features, tech stack, "
        "folder structure, setup and run instructions, and usage.",
        "",
        "Project summary:",
        json.dumps(
            {k: structure[k] for k in ("name", "languages", "key_files", "total_files")}, indent=2
        ),
        "",
        "Folder tree:",
        "\n".join(structure["tree"][:120]),
    ]
    for name in DOC_KEY_FILES:
        if name in key_blocks:
            parts += ["", key_blocks[name][:6000]]
    return "\n".join(parts)
