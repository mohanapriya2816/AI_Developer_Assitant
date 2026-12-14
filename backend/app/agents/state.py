"""The data that flows through the workflow (LangGraph calls this the 'state').

Everything in it is plain dicts, lists and strings, so it can be saved by LangGraph's
in-memory checkpointer while the workflow waits for the human's approval.
"""
from typing import TypedDict


class WorkflowState(TypedDict, total=False):
    repo: str                  # label shown in the report, e.g. "my-notes-app"
    status: str                # running | awaiting_approval | rejected | completed
    steps: list[str]           # steps finished so far, in order
    files: list[str]           # files chosen for review
    analysis: dict             # RepoAnalysis
    file_reviews: list[dict]   # [{"path": ..., "review": CodeReview}]
    review_errors: list[dict]  # [{"path": ..., "error": ...}] files that could not be reviewed
    plan: dict                 # ImprovementPlan
    approval: dict             # {"approved": bool, "note": str}
    report: str                # final Markdown report (only after approval)
