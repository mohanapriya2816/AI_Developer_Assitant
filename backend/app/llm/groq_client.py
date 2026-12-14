"""Creates the Groq chat model through LangChain.

The API key comes from backend/.env (via config.py) and is passed straight to
LangChain. It is never sent to the frontend.
"""
from app.config import Settings, get_settings


class LLMConfigError(Exception):
    """The Groq API key is missing."""


def get_llm(settings: Settings | None = None, temperature: float = 0.0):
    """Return a LangChain ChatGroq model.

    temperature 0 makes answers as repeatable as possible, which suits code review.
    """
    settings = settings or get_settings()
    if not settings.groq_configured:
        raise LLMConfigError("GROQ_API_KEY is not set in backend/.env")
    # Imported here so the rest of the app (and most tests) work without langchain-groq.
    from langchain_groq import ChatGroq

    return ChatGroq(
        model=settings.groq_model,
        api_key=settings.groq_api_key,
        temperature=temperature,
        max_retries=2,      # network hiccups and rate limits are retried by the library
        timeout=60,
    )
