from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    """Liveness check plus which integrations are configured (booleans only)."""
    return {"status": "ok", **get_settings().public_status()}
