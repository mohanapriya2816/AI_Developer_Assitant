"""Routes for the review workflow: start, (human) decision, status.

Flow:  POST /api/review/start  ->  status "awaiting_approval" + the proposed plan
       POST /api/review/{id}/decision {approved: true|false}  ->  final report (or rejected)
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Path as PathParam

from app.agents.readers import LocalReader
from app.agents.workflow import (build_workflow, get_status, new_thread_id, resume_workflow,
                                 start_workflow)
from app.api.deps import ReviewRegistry, llm_dep, registry_dep, settings_dep
from app.config import Settings
from app.schemas.api import DecisionRequest, RepoRequest
from app.services import repo_service as svc

router = APIRouter(prefix="/api/review", tags=["review"])

THREAD_ID = PathParam(..., pattern=r"^[0-9a-f]{32}$")


def public_result(result: dict) -> dict:
    """The fields the frontend needs (no internals)."""
    state = result["state"]
    return {
        "thread_id": result["thread_id"],
        "status": result["status"],
        "repo": state.get("repo"),
        "steps": state.get("steps", []),
        "analysis": state.get("analysis"),
        "file_reviews": state.get("file_reviews", []),
        "review_errors": state.get("review_errors", []),
        "plan": state.get("plan"),
        "approval": state.get("approval"),
        "approval_request": result.get("approval_request"),
        "report": state.get("report"),
    }


def _known(registry: ReviewRegistry, thread_id: str) -> None:
    if registry.repo_for(thread_id) is None:
        raise HTTPException(status_code=404, detail="Unknown review. It may have expired; start a new one.")


@router.post("/start")
async def start(body: RepoRequest, settings: Settings = Depends(settings_dep), llm=Depends(llm_dep),
                registry: ReviewRegistry = Depends(registry_dep)) -> dict:
    """Run analysis, review and suggestions, then pause for human approval. Can take a minute."""
    path = svc.resolve_repo(settings, body.repo)
    thread_id = new_thread_id()
    async with svc.open_repo(path, settings) as client:
        graph = build_workflow(LocalReader(client, svc.repo_label(path)), llm, registry.saver)
        result = await start_workflow(graph, svc.repo_label(path), thread_id)
    registry.add(thread_id, path)
    return public_result(result)


@router.post("/{thread_id}/decision")
async def decide(body: DecisionRequest, thread_id: str = THREAD_ID,
                 registry: ReviewRegistry = Depends(registry_dep)) -> dict:
    """The human's answer. Approve -> final report. Reject -> workflow ends, nothing is changed."""
    _known(registry, thread_id)
    graph = build_workflow(None, None, registry.saver)       # no repository connection needed now
    result = await resume_workflow(graph, thread_id, body.approved, body.note)
    return public_result(result)


@router.get("/{thread_id}")
async def status(thread_id: str = THREAD_ID, registry: ReviewRegistry = Depends(registry_dep)) -> dict:
    _known(registry, thread_id)
    graph = build_workflow(None, None, registry.saver)
    return public_result(await get_status(graph, thread_id))
