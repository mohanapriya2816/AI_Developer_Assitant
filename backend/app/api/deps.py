"""Shared helpers for the routes (FastAPI 'dependencies')."""
from collections import OrderedDict

from fastapi import Request

from app.agents.workflow import new_checkpointer
from app.config import Settings, get_settings
from app.llm.groq_client import get_llm

MAX_REMEMBERED_REVIEWS = 50


def settings_dep() -> Settings:
    return get_settings()


def llm_dep():
    """A fresh Groq model per request. Tests replace this with a fake."""
    return get_llm()


class ReviewRegistry:
    """Remembers which review threads exist. Memory only: restart the server and it is gone.

    The LangGraph checkpointer holds each paused workflow. A thread id is a random 32-character
    value, and only the newest MAX_REMEMBERED_REVIEWS are kept, so memory cannot grow forever.
    """

    def __init__(self, limit: int = MAX_REMEMBERED_REVIEWS):
        self.saver = new_checkpointer()
        self._limit = limit
        self._threads: OrderedDict[str, str] = OrderedDict()      # thread_id -> repo folder

    def add(self, thread_id: str, repo: str) -> None:
        self._threads[thread_id] = repo
        while len(self._threads) > self._limit:
            old_id, _ = self._threads.popitem(last=False)
            delete = getattr(self.saver, "delete_thread", None)
            if delete:
                delete(old_id)

    def repo_for(self, thread_id: str) -> str | None:
        return self._threads.get(thread_id)


def registry_dep(request: Request) -> ReviewRegistry:
    registry = getattr(request.app.state, "review_registry", None)
    if registry is None:                       # created on first use
        registry = ReviewRegistry()
        request.app.state.review_registry = registry
    return registry
