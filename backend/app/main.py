from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api import ai, health, repo, review
from app.api.errors import register_error_handlers
from app.config import get_settings

settings = get_settings()

app = FastAPI(
    title="AI Developer Assistant",
    description="Read-only repository analysis using MCP, LangChain and LangGraph.",
    version="0.9.0",
)

# Only the React dev server may call this API from a browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

register_error_handlers(app)
app.include_router(health.router)
app.include_router(repo.router)
app.include_router(ai.router)
app.include_router(review.router)


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    """The API has no web page of its own: send visitors to the interactive docs."""
    return RedirectResponse("/docs")
