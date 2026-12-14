"""Application settings, read from environment variables.

Secrets (GROQ_API_KEY, GITHUB_PERSONAL_ACCESS_TOKEN) live only in the backend
process. They are never returned by any API route: use `public_status()` for
anything that is sent to the frontend.
"""
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# backend/.env (ignored by git). Real environment variables take priority.
BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

PLACEHOLDERS = {
    "",
    "your_groq_api_key_here",
    "your_github_token_here",
    "/absolute/path/to/folder/containing/your/repos",
}


def _clean(value: str | None) -> str:
    value = (value or "").strip()
    return "" if value in PLACEHOLDERS else value


@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    groq_model: str
    github_token: str
    allowed_repo_root: str
    host: str
    port: int
    frontend_origin: str

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def github_configured(self) -> bool:
        return bool(self.github_token)

    @property
    def filesystem_root_configured(self) -> bool:
        return bool(self.allowed_repo_root) and Path(self.allowed_repo_root).is_dir()

    def is_allowed_repo(self, path: str) -> bool:
        """True only if `path` is ALLOWED_REPO_ROOT itself or a folder inside it."""
        if not self.filesystem_root_configured:
            return False
        try:
            root = Path(self.allowed_repo_root).resolve()
            target = Path(path).expanduser().resolve()
        except (OSError, RuntimeError):
            return False
        return target.is_dir() and (target == root or root in target.parents)

    def public_status(self) -> dict:
        """Safe-to-expose summary: booleans only, never the secret values."""
        return {
            "groq_configured": self.groq_configured,
            "groq_model": self.groq_model,
            "github_configured": self.github_configured,
            "filesystem_root_configured": self.filesystem_root_configured,
        }


def load_settings() -> Settings:
    return Settings(
        groq_api_key=_clean(os.getenv("GROQ_API_KEY")),
        groq_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip(),
        github_token=_clean(os.getenv("GITHUB_PERSONAL_ACCESS_TOKEN")),
        allowed_repo_root=_clean(os.getenv("ALLOWED_REPO_ROOT")),
        host=os.getenv("BACKEND_HOST", "127.0.0.1"),
        port=int(os.getenv("BACKEND_PORT", "8000")),
        frontend_origin=os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"),
    )


@lru_cache
def get_settings() -> Settings:
    return load_settings()
