"""The five workflow steps as plain functions.

Each step receives the current state and returns ONLY the keys it changes. They contain
no LangGraph code (except the approval step's `interrupt`, which can be replaced in
tests), so they are easy to test.

Nothing here writes to the repository: the reader is read-only and the report is only
returned as text.
"""
import asyncio
from collections.abc import Callable

from app.agents.readers import RepoReader
from app.llm import chains
from app.llm.chains import LLMError
from app.mcp_client.client import MCPToolError
from app.schemas.review import CodeReview, Finding, ImprovementPlan

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
QUALITY_ORDER = {"poor": 0, "fair": 1, "good": 2, "excellent": 3}
MAX_FINDINGS_FOR_PLAN = 30


class WorkflowError(Exception):
    """The workflow cannot continue (nothing could be reviewed, nothing to approve...)."""


def _done(state: dict, step: str) -> list[str]:
    return [*state.get("steps", []), step]


# ------------------------------------------------------------ 1. repository analysis
async def analyze_step(state: dict, reader: RepoReader, llm, max_files: int) -> dict:
    overview = await reader.overview(max_files)
    analysis = await asyncio.to_thread(
        chains.analyze_repository, llm, overview.metadata, overview.key_files)
    return {
        "status": "running",
        "files": overview.files,
        "analysis": analysis.model_dump(),
        "steps": _done(state, "analysis"),
    }


# ------------------------------------------------------------ 2. code review
async def review_step(state: dict, reader: RepoReader, llm) -> dict:
    reviews: list[dict] = []
    errors: list[dict] = []
    for path in state.get("files", []):
        try:
            prompt = await reader.review_prompt(path)
            review = await asyncio.to_thread(chains.review_code, llm, prompt, path)
            reviews.append({"path": path, "review": review.model_dump()})
        except (LLMError, MCPToolError) as exc:       # one bad file must not stop the rest
            errors.append({"path": path, "error": str(exc)})
    if state.get("files") and not reviews:
        raise WorkflowError(f"No file could be reviewed. First error: {errors[0]['error']}")
    return {"file_reviews": reviews, "review_errors": errors, "steps": _done(state, "review")}


def merge_reviews(file_reviews: list[dict]) -> CodeReview:
    """Combine per-file reviews into one: all findings (most severe first), worst quality."""
    findings: list[Finding] = []
    qualities: list[str] = []
    for item in file_reviews:
        review = CodeReview.model_validate(item["review"])
        qualities.append(review.overall_quality)
        findings.extend(review.findings)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.file, f.line or 0))
    worst = min(qualities, key=QUALITY_ORDER.__getitem__) if qualities else "good"
    return CodeReview(
        summary=f"Combined review of {len(file_reviews)} file(s): {len(findings)} finding(s).",
        overall_quality=worst,
        findings=findings,
    )


# ------------------------------------------------------------ 3. improvement suggestions
async def suggest_step(state: dict, llm) -> dict:
    merged = merge_reviews(state.get("file_reviews", []))
    if merged.findings:
        capped = merged.model_copy(update={"findings": merged.findings[:MAX_FINDINGS_FOR_PLAN]})
        plan = await asyncio.to_thread(chains.plan_improvements, llm, capped)
    else:
        plan = ImprovementPlan()                 # nothing found, so no model call is needed
    return {"plan": plan.model_dump(), "steps": _done(state, "suggestions")}


# ------------------------------------------------------------ 4. human approval
def _default_ask(payload: dict):
    from langgraph.types import interrupt        # pauses the graph until the human answers
    return interrupt(payload)


def approval_step(state: dict, ask: Callable[[dict], object] = _default_ask) -> dict:
    """Pause and wait for a person to approve or reject. Changes nothing in the repository."""
    merged = merge_reviews(state.get("file_reviews", []))
    plan = state.get("plan", {})
    answer = ask({
        "message": "Review the findings and proposed improvements. "
                   "Nothing has been changed in your repository.",
        "finding_count": len(merged.findings),
        "improvement_count": len(plan.get("improvements", [])),
        "plan": plan,
        "read_only": True,
    })
    if isinstance(answer, dict):
        approved, note = bool(answer.get("approved")), str(answer.get("note", ""))[:1000]
    else:
        approved, note = bool(answer), ""
    return {
        "approval": {"approved": approved, "note": note},
        "status": "approved" if approved else "rejected",
        "steps": _done(state, "approval"),
    }


def route_after_approval(state: dict) -> str:
    return "report" if state.get("approval", {}).get("approved") else "end"


# ------------------------------------------------------------ 5. final report
def render_report(state: dict) -> str:
    repo = state.get("repo", "repository")
    analysis = state.get("analysis", {})
    merged = merge_reviews(state.get("file_reviews", []))
    plan = state.get("plan", {})
    approval = state.get("approval", {})
    lines = [f"# Code Review Report: {repo}", ""]

    lines += ["## Project overview", "", analysis.get("purpose", "Not available."), ""]
    if analysis.get("tech_stack"):
        lines += [f"**Tech stack:** {', '.join(analysis['tech_stack'])}", ""]
    if analysis.get("architecture"):
        lines += [f"**Architecture:** {analysis['architecture']}", ""]

    lines += [f"## Code review (overall quality: {merged.overall_quality})", ""]
    reviewed = [item["path"] for item in state.get("file_reviews", [])]
    lines += [f"Files reviewed ({len(reviewed)}): " + (", ".join(f"`{p}`" for p in reviewed) or "none"), ""]
    if merged.findings:
        for severity in ("high", "medium", "low"):
            group = [f for f in merged.findings if f.severity == severity]
            if not group:
                continue
            lines += [f"### {severity.capitalize()} severity ({len(group)})", ""]
            for f in group:
                where = f"{f.file}:{f.line}" if f.line else f.file
                lines += [f"- **{f.title}** (`{where}`)",
                          f"  - Problem: {f.explanation}",
                          f"  - Suggested fix: {f.suggestion}"]
            lines.append("")
    else:
        lines += ["No problems were found in the reviewed files.", ""]

    improvements = plan.get("improvements", [])
    lines += ["## Approved improvements", ""]
    if improvements:
        for i, item in enumerate(improvements, start=1):
            files = ", ".join(f"`{p}`" for p in item.get("files", [])) or "n/a"
            lines += [f"{i}. **{item['title']}** (effort: {item['effort']})",
                      f"   - Why: {item['rationale']}",
                      f"   - Files: {files}"]
        lines.append("")
    else:
        lines += ["No improvements were proposed.", ""]

    if state.get("review_errors"):
        lines += ["## Files that could not be reviewed", ""]
        lines += [f"- `{e['path']}`: {e['error']}" for e in state["review_errors"]]
        lines.append("")

    lines += ["## Approval", "",
              f"Approved: {'yes' if approval.get('approved') else 'no'}"]
    if approval.get("note"):
        lines.append(f"Reviewer note: {approval['note']}")
    lines += ["", "---",
              "*This analysis was read-only. No source files were modified. "
              "Any code change must be requested and approved separately.*"]
    return "\n".join(lines)


def report_step(state: dict) -> dict:
    return {"report": render_report(state), "status": "completed", "steps": _done(state, "report")}
