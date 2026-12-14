"""Step 7 tests.

Part A tests the workflow steps directly (real MCP connection, fake model).
Part B tests the LangGraph wiring; it is skipped automatically if langgraph is missing.
"""
import asyncio

import pytest
from fakes import ScriptedLLM, make_review

from app.agents import nodes
from app.agents.nodes import WorkflowError
from app.agents.readers import LocalReader
from app.llm.chains import LLMError
from app.mcp_client.client import MCPClient


def run(coro):
    return asyncio.run(coro)


def snapshot_of(folder):
    return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def with_reader(repo, fn):
    """Run `fn(reader)` (an async function) with a connected LocalReader."""
    async def go():
        async with MCPClient.for_local_repo(str(repo)) as client:
            return await fn(LocalReader(client, repo.name))
    return run(go())


# ============================================================== Part A: the steps
def test_analyze_step_collects_files_and_analysis(sample_repo):
    llm = ScriptedLLM()
    out = with_reader(sample_repo, lambda r: nodes.analyze_step({"steps": []}, r, llm, max_files=5))
    assert out["analysis"]["purpose"] == "A demo project."
    assert set(out["files"]) == {"src/app.py", "src/utils.js"}
    assert out["steps"] == ["analysis"] and out["status"] == "running"


def test_reader_reads_key_files_without_line_numbers(sample_repo):
    overview = with_reader(sample_repo, lambda r: r.overview(5))
    assert overview.key_files["requirements.txt"].strip() == "flask"      # no "1: " prefix
    assert "README.md" in overview.key_files


def test_max_files_limits_the_review_list(sample_repo):
    out = with_reader(sample_repo, lambda r: nodes.analyze_step({}, r, ScriptedLLM(), max_files=1))
    assert len(out["files"]) == 1


def test_review_step_reviews_every_file(sample_repo):
    llm = ScriptedLLM([make_review()])
    state = {"files": ["src/app.py", "src/utils.js"], "steps": ["analysis"]}
    out = with_reader(sample_repo, lambda r: nodes.review_step(state, r, llm))
    assert [x["path"] for x in out["file_reviews"]] == ["src/app.py", "src/utils.js"]
    assert out["file_reviews"][0]["review"]["findings"][0]["file"] == "src/app.py"
    assert out["review_errors"] == [] and out["steps"] == ["analysis", "review"]


def test_review_step_survives_one_failing_file(sample_repo):
    llm = ScriptedLLM([LLMError("rate limited"), make_review()])
    state = {"files": ["src/app.py", "src/utils.js"]}
    out = with_reader(sample_repo, lambda r: nodes.review_step(state, r, llm))
    assert len(out["file_reviews"]) == 1
    assert out["review_errors"][0]["path"] == "src/app.py"
    assert "rate limited" in out["review_errors"][0]["error"]


def test_review_step_records_unreadable_file_instead_of_crashing(sample_repo):
    state = {"files": ["src/logo.bin", "src/app.py"]}               # first one is binary
    out = with_reader(sample_repo, lambda r: nodes.review_step(state, r, ScriptedLLM()))
    assert [x["path"] for x in out["file_reviews"]] == ["src/app.py"]
    assert out["review_errors"][0]["path"] == "src/logo.bin"


def test_review_step_fails_clearly_when_nothing_can_be_reviewed(sample_repo):
    llm = ScriptedLLM([LLMError("down")])
    with pytest.raises(WorkflowError, match="No file could be reviewed"):
        with_reader(sample_repo, lambda r: nodes.review_step({"files": ["src/app.py"]}, r, llm))


def test_merge_reviews_sorts_by_severity_and_takes_worst_quality():
    merged = nodes.merge_reviews([
        {"path": "a.py", "review": make_review("a.py", "low", "good").model_dump()},
        {"path": "b.py", "review": make_review("b.py", "high", "poor").model_dump()},
        {"path": "c.py", "review": make_review("c.py", "medium", "excellent").model_dump()},
    ])
    assert [f.severity for f in merged.findings] == ["high", "medium", "low"]
    assert merged.overall_quality == "poor"


def test_suggest_step_calls_model_when_there_are_findings():
    llm = ScriptedLLM()
    state = {"file_reviews": [{"path": "a.py", "review": make_review("a.py").model_dump()}], "steps": []}
    out = asyncio.run(nodes.suggest_step(state, llm))
    assert out["plan"]["improvements"][0]["title"] == "Validate input"
    assert "ImprovementPlan" in llm.calls


def test_suggest_step_skips_model_when_no_findings():
    llm = ScriptedLLM()
    state = {"file_reviews": [{"path": "a.py", "review": make_review(with_finding=False).model_dump()}]}
    out = asyncio.run(nodes.suggest_step(state, llm))
    assert out["plan"]["improvements"] == [] and llm.calls == []


STATE_FOR_APPROVAL = {
    "file_reviews": [{"path": "a.py", "review": make_review("a.py").model_dump()}],
    "plan": {"improvements": [{"title": "t", "rationale": "r", "files": [], "effort": "small"}]},
    "steps": ["analysis", "review", "suggestions"],
}


def test_approval_step_asks_with_a_read_only_payload_and_accepts_yes():
    asked = {}

    def ask(payload):
        asked.update(payload)
        return {"approved": True, "note": "looks good"}

    out = nodes.approval_step(STATE_FOR_APPROVAL, ask=ask)
    assert asked["read_only"] is True and asked["finding_count"] == 1 and asked["improvement_count"] == 1
    assert "Nothing has been changed" in asked["message"]
    assert out["approval"] == {"approved": True, "note": "looks good"} and out["status"] == "approved"


@pytest.mark.parametrize("answer", [{"approved": False}, False, None, {}, "garbage-without-approved"])
def test_approval_step_treats_anything_but_yes_as_rejection(answer):
    if answer == "garbage-without-approved":
        answer = {"approved": 0, "note": "x" * 5000}
    out = nodes.approval_step(STATE_FOR_APPROVAL, ask=lambda payload: answer)
    assert out["approval"]["approved"] is False and out["status"] == "rejected"
    assert len(out["approval"]["note"]) <= 1000


def test_routing_after_approval():
    assert nodes.route_after_approval({"approval": {"approved": True}}) == "report"
    assert nodes.route_after_approval({"approval": {"approved": False}}) == "end"
    assert nodes.route_after_approval({}) == "end"


def test_report_contains_all_sections_and_the_read_only_promise():
    state = {
        "repo": "demo", "analysis": {"purpose": "A demo project.", "tech_stack": ["Python"],
                                      "architecture": "Single package."},
        "file_reviews": [{"path": "a.py", "review": make_review("a.py").model_dump()}],
        "review_errors": [{"path": "b.py", "error": "binary"}],
        "plan": {"improvements": [{"title": "Validate input", "rationale": "avoid crashes",
                                   "files": ["a.py"], "effort": "small"}]},
        "approval": {"approved": True, "note": "ok"}, "steps": [],
    }
    report = nodes.render_report(state)
    for expected in ("# Code Review Report: demo", "A demo project.", "High severity (1)",
                     "Problem in a.py", "`a.py:3`", "Validate input", "b.py", "Approved: yes",
                     "Reviewer note: ok", "No source files were modified"):
        assert expected in report, expected


def test_report_for_clean_repo():
    state = {"repo": "clean", "analysis": {"purpose": "p"},
             "file_reviews": [{"path": "a.py", "review": make_review(with_finding=False).model_dump()}],
             "plan": {"improvements": []}, "approval": {"approved": True}}
    report = nodes.render_report(state)
    assert "No problems were found" in report and "No improvements were proposed" in report


def test_all_steps_leave_the_repository_untouched(sample_repo):
    before = snapshot_of(sample_repo)
    llm = ScriptedLLM()

    async def everything(reader):
        state = {"repo": "demo", "steps": []}
        state.update(await nodes.analyze_step(state, reader, llm, 5))
        state.update(await nodes.review_step(state, reader, llm))
        state.update(await nodes.suggest_step(state, llm))
        state.update(nodes.approval_step(state, ask=lambda p: {"approved": True}))
        state.update(nodes.report_step(state))
        return state

    final = with_reader(sample_repo, everything)
    assert final["status"] == "completed" and final["steps"] == [
        "analysis", "review", "suggestions", "approval", "report"]
    assert snapshot_of(sample_repo) == before


# ============================================================== Part B: LangGraph wiring
def run_graph(sample_repo, llm, decide):
    """start -> (paused) -> optionally resume. `decide` is None or (approved, note)."""
    pytest.importorskip("langgraph")
    from app.agents.workflow import build_workflow, new_checkpointer, resume_workflow, start_workflow

    saver = new_checkpointer()

    async def go():
        async with MCPClient.for_local_repo(str(sample_repo)) as client:
            graph = build_workflow(LocalReader(client, sample_repo.name), llm, saver)
            first = await start_workflow(graph, sample_repo.name, "thread-1")
        second = None
        if decide is not None:         # the MCP connection is already closed; resume must not need it
            graph = build_workflow(None, None, saver)
            second = await resume_workflow(graph, "thread-1", *decide)
        return first, second

    return run(go())


def test_graph_pauses_for_human_approval(sample_repo):
    first, _ = run_graph(sample_repo, ScriptedLLM(), None)
    assert first["status"] == "awaiting_approval"
    assert first["approval_request"]["read_only"] is True
    assert first["approval_request"]["finding_count"] >= 1
    assert first["state"]["steps"] == ["analysis", "review", "suggestions"]
    assert "report" not in first["state"]                    # no report before approval


def test_graph_approved_produces_final_report(sample_repo):
    _, done = run_graph(sample_repo, ScriptedLLM(), (True, "ship it"))
    assert done["status"] == "completed"
    assert done["state"]["steps"][-2:] == ["approval", "report"]
    assert "Reviewer note: ship it" in done["state"]["report"]


def test_graph_rejected_ends_without_report(sample_repo):
    _, done = run_graph(sample_repo, ScriptedLLM(), (False, "not now"))
    assert done["status"] == "rejected"
    assert "report" not in done["state"] and done["approval_request"] is None


def test_graph_never_modifies_the_repository(sample_repo):
    before = snapshot_of(sample_repo)
    run_graph(sample_repo, ScriptedLLM(), (True, ""))
    assert snapshot_of(sample_repo) == before


def test_resume_without_pause_is_refused(sample_repo):
    pytest.importorskip("langgraph")
    from app.agents.workflow import build_workflow, new_checkpointer, resume_workflow

    graph = build_workflow(None, None, new_checkpointer())
    with pytest.raises(WorkflowError, match="not waiting"):
        run(resume_workflow(graph, "never-started", True))
