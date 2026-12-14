"""LangGraph wiring:

    START -> analyze -> review -> suggest -> approval -+-> report -> END
                                                       |
                                                       +-> END   (rejected)

LangGraph decides the ORDER and pauses at 'approval'. The work of each step lives in
nodes.py. A checkpointer (in memory only, nothing is written to disk or a database)
keeps the state while the workflow waits for the human.

Using it:
    graph = build_workflow(reader, llm, checkpointer)          # first call
    result = await start_workflow(graph, "my-app", thread_id)  # runs until approval
    ...                                                        # human decides in the UI
    graph = build_workflow(None, None, checkpointer)           # the reader is not needed after the pause
    result = await resume_workflow(graph, thread_id, approved=True)
"""
import uuid

from app.agents import nodes
from app.agents.nodes import WorkflowError
from app.agents.readers import RepoReader
from app.agents.state import WorkflowState

DEFAULT_MAX_FILES = 5


def new_checkpointer():
    """In-memory checkpointer: forgets everything when the server restarts (by design)."""
    try:
        from langgraph.checkpoint.memory import InMemorySaver as Saver
    except ImportError:                                  # older LangGraph versions
        from langgraph.checkpoint.memory import MemorySaver as Saver
    return Saver()


def new_thread_id() -> str:
    return uuid.uuid4().hex


def build_workflow(reader: RepoReader | None, llm, checkpointer=None, max_files: int = DEFAULT_MAX_FILES):
    from langgraph.graph import END, START, StateGraph

    async def analyze(state: WorkflowState):
        return await nodes.analyze_step(state, reader, llm, max_files)

    async def review(state: WorkflowState):
        return await nodes.review_step(state, reader, llm)

    async def suggest(state: WorkflowState):
        return await nodes.suggest_step(state, llm)

    async def approval(state: WorkflowState):
        return nodes.approval_step(state)

    async def report(state: WorkflowState):
        return nodes.report_step(state)

    graph = StateGraph(WorkflowState)
    graph.add_node("analyze", analyze)
    graph.add_node("review", review)
    graph.add_node("suggest", suggest)
    graph.add_node("approval", approval)
    graph.add_node("report", report)

    graph.add_edge(START, "analyze")
    graph.add_edge("analyze", "review")
    graph.add_edge("review", "suggest")
    graph.add_edge("suggest", "approval")
    graph.add_conditional_edges("approval", nodes.route_after_approval, {"report": "report", "end": END})
    graph.add_edge("report", END)

    return graph.compile(checkpointer=checkpointer or new_checkpointer())


# ---------------------------------------------------------------- running it
def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


async def _snapshot(graph, thread_id: str, raw_result: dict | None = None) -> dict:
    """Describe where the workflow is: finished, rejected, or waiting for approval."""
    snap = await graph.aget_state(_config(thread_id))
    state = dict(snap.values)
    if snap.next:                                        # something is still to run: we are paused
        request = None
        for task in snap.tasks:
            for item in getattr(task, "interrupts", ()):
                request = item.value
        if request is None and raw_result and raw_result.get("__interrupt__"):
            request = raw_result["__interrupt__"][0].value
        state["status"] = "awaiting_approval"
        return {"thread_id": thread_id, "status": "awaiting_approval",
                "state": state, "approval_request": request}
    return {"thread_id": thread_id, "status": state.get("status", "completed"),
            "state": state, "approval_request": None}


async def start_workflow(graph, repo_label: str, thread_id: str | None = None) -> dict:
    thread_id = thread_id or new_thread_id()
    raw = await graph.ainvoke(
        {"repo": repo_label, "status": "running", "steps": []}, _config(thread_id))
    return await _snapshot(graph, thread_id, raw)


async def resume_workflow(graph, thread_id: str, approved: bool, note: str = "") -> dict:
    from langgraph.types import Command

    before = await _snapshot(graph, thread_id)
    if before["status"] != "awaiting_approval":
        raise WorkflowError("This workflow is not waiting for approval.")
    raw = await graph.ainvoke(
        Command(resume={"approved": bool(approved), "note": note}), _config(thread_id))
    return await _snapshot(graph, thread_id, raw)


async def get_status(graph, thread_id: str) -> dict:
    """Current status of a workflow (used when the page is reloaded)."""
    return await _snapshot(graph, thread_id)
