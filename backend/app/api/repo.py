"""Routes for connecting to and exploring a repository (read-only)."""
from fastapi import APIRouter, Depends, Query

from app.api.deps import settings_dep
from app.config import Settings
from app.schemas.api import RepoRequest
from app.services import repo_service as svc

router = APIRouter(prefix="/api", tags=["repository"])

REPO = Query(..., min_length=1, max_length=500, description="Folder path from /api/projects")


@router.get("/projects")
def projects(settings: Settings = Depends(settings_dep)) -> dict:
    """Project folders inside ALLOWED_REPO_ROOT that the user can connect to."""
    return {"root_configured": settings.filesystem_root_configured,
            "projects": svc.list_projects(settings)}


@router.post("/repo/summary")
async def summary(body: RepoRequest, settings: Settings = Depends(settings_dep)) -> dict:
    """Connect: metadata, languages, key files and folder tree."""
    path = svc.resolve_repo(settings, body.repo)
    async with svc.open_repo(path, settings) as client:
        return await svc.repo_summary(client)


@router.get("/repo/files")
async def files(repo: str = REPO, directory: str = Query(".", alias="dir", max_length=500),
                settings: Settings = Depends(settings_dep)) -> dict:
    """File explorer: the entries of one folder."""
    path = svc.resolve_repo(settings, repo)
    async with svc.open_repo(path, settings) as client:
        return {"dir": directory, "entries": await svc.list_dir(client, directory)}


@router.get("/repo/file")
async def file(repo: str = REPO, path: str = Query(..., min_length=1, max_length=500),
               settings: Settings = Depends(settings_dep)) -> dict:
    """Code viewer: the text of one file."""
    folder = svc.resolve_repo(settings, repo)
    async with svc.open_repo(folder, settings) as client:
        return await svc.read_file_for_ui(client, path)
