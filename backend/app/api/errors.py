"""Turns our own exceptions into clean HTTP errors (never a raw stack trace for the user)."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.agents.nodes import WorkflowError
from app.llm.chains import LLMError
from app.llm.groq_client import LLMConfigError
from app.mcp_client.client import MCPToolError
from app.services.repo_service import RepoAccessError

# exception class -> (HTTP status, what it means)
ERROR_MAP = {
    RepoAccessError: 403,     # folder not allowed
    MCPToolError: 400,        # bad path, binary file, unknown file ...
    WorkflowError: 409,       # workflow cannot continue / not waiting for approval
    LLMConfigError: 503,      # GROQ_API_KEY missing
    LLMError: 502,            # Groq failed (rate limit, bad output ...); message is already redacted
}


def register_error_handlers(app: FastAPI) -> None:
    for exc_class, status in ERROR_MAP.items():
        async def handler(request: Request, exc: Exception, _status: int = status):
            return JSONResponse(status_code=_status, content={"detail": str(exc)})

        app.add_exception_handler(exc_class, handler)
