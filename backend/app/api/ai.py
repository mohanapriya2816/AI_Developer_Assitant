"""Routes that use the AI: chat, explain a file, generate documentation."""
import asyncio

from fastapi import APIRouter, Depends

from app.api.deps import llm_dep, settings_dep
from app.config import Settings
from app.llm import chains
from app.mcp_client.client import MCPToolError
from app.schemas.api import ChatRequest, ExplainRequest, RepoRequest
from app.services import repo_service as svc
from app.services.chat_context import build_chat_context

router = APIRouter(prefix="/api", tags=["ai"])


@router.post("/chat")
async def chat(body: ChatRequest, settings: Settings = Depends(settings_dep), llm=Depends(llm_dep)) -> dict:
    """Answer a question about the repository using the files found through MCP."""
    path = svc.resolve_repo(settings, body.repo)
    async with svc.open_repo(path, settings) as client:
        context, sources = await build_chat_context(client, body.question)
    answer = await asyncio.to_thread(chains.answer_question, llm, body.question, context)
    return {"answer": answer, "sources": sources}


@router.post("/explain")
async def explain(body: ExplainRequest, settings: Settings = Depends(settings_dep), llm=Depends(llm_dep)) -> dict:
    """Explain one file, or one function/class inside it."""
    path = svc.resolve_repo(settings, body.repo)
    async with svc.open_repo(path, settings) as client:
        try:
            prompt = await client.get_prompt("explain_code", {"file_path": body.file, "focus": body.focus})
        except MCPToolError:
            raise MCPToolError("Could not read that file (binary, missing or outside the repository)") from None
    explanation = await asyncio.to_thread(chains.explain_code, llm, prompt)
    return {"file": body.file, "explanation": explanation}


@router.post("/docs")
async def docs(body: RepoRequest, settings: Settings = Depends(settings_dep), llm=Depends(llm_dep)) -> dict:
    """Generate a README (Markdown) for the repository. The file is NOT written to disk."""
    path = svc.resolve_repo(settings, body.repo)
    async with svc.open_repo(path, settings) as client:
        prompt = await client.get_prompt("generate_docs", {"doc_type": "README"})
    markdown = await asyncio.to_thread(chains.generate_docs, llm, prompt)
    return {"markdown": markdown}
