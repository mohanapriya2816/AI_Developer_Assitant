"""Request bodies for the HTTP API (Pydantic validates them before any code runs)."""
from pydantic import BaseModel, Field

PATH = Field(min_length=1, max_length=500)


class RepoRequest(BaseModel):
    repo: str = PATH                      # absolute folder path, chosen from /api/projects


class ChatRequest(RepoRequest):
    question: str = Field(min_length=1, max_length=1000)


class ExplainRequest(RepoRequest):
    file: str = PATH                      # path relative to the repository
    focus: str = Field(default="", max_length=200)   # optional function or class name


class DecisionRequest(BaseModel):
    approved: bool
    note: str = Field(default="", max_length=1000)
