"""Run the whole workflow on a local folder, from the terminal. From the backend folder:

    python scripts/workflow_demo.py F:\\Projects\\my-notes-app

Steps: analysis -> review -> suggestions -> YOU approve or reject -> final report.
The repository is only READ. The report is saved next to this script's parent folder as
workflow_report.md (inside backend/, never inside your repository).
"""
import asyncio
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.agents.readers import LocalReader                                   # noqa: E402
from app.agents.workflow import (build_workflow, new_checkpointer,           # noqa: E402
                                 resume_workflow, start_workflow)
from app.config import get_settings                                          # noqa: E402
from app.llm.chains import LLMError                                          # noqa: E402
from app.llm.groq_client import LLMConfigError, get_llm                      # noqa: E402
from app.mcp_client.client import MCPClient                                  # noqa: E402
from app.agents.nodes import WorkflowError                                   # noqa: E402


async def main(folder: str) -> None:
    settings = get_settings()
    if not settings.is_allowed_repo(folder):
        sys.exit(f"Refused: '{folder}' is not inside ALLOWED_REPO_ROOT "
                 f"({settings.allowed_repo_root or 'not set'}). Check backend/.env.")
    try:
        llm = get_llm()
    except LLMConfigError as exc:
        sys.exit(str(exc))

    name = Path(folder).name
    saver = new_checkpointer()
    print(f"Analysing and reviewing '{name}' (this takes a minute)...\n")
    try:
        async with MCPClient.for_local_repo(folder) as client:
            graph = build_workflow(LocalReader(client, name), llm, saver)
            result = await start_workflow(graph, name, "demo")
    except (LLMError, WorkflowError) as exc:
        sys.exit(f"Workflow failed: {exc}")

    state = result["state"]
    print("Project:", state["analysis"]["purpose"])
    print("Files reviewed:", ", ".join(r["path"] for r in state["file_reviews"]))
    for err in state.get("review_errors", []):
        print(f"  (skipped {err['path']}: {err['error']})")
    request = result["approval_request"]
    print(f"\nFindings: {request['finding_count']}   Proposed improvements: {request['improvement_count']}")
    for item in request["plan"]["improvements"]:
        print(f"  - [{item['effort']}] {item['title']}")
    print("\nNothing has been changed in your repository.")

    answer = input("\nApprove these improvements and create the final report? [y/N] ").strip().lower()
    note = input("Optional note (press Enter to skip): ").strip() if answer == "y" else ""
    graph = build_workflow(None, None, saver)        # the repository connection is no longer needed
    final = await resume_workflow(graph, "demo", approved=(answer == "y"), note=note)

    if final["status"] == "completed":
        out = BACKEND / "workflow_report.md"
        out.write_text(final["state"]["report"], encoding="utf-8")
        print(f"\n{final['state']['report']}\n\nReport saved to: {out}")
    else:
        print("\nRejected. No report was created and nothing was changed.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/workflow_demo.py <path-to-a-repository-folder>")
    asyncio.run(main(sys.argv[1]))
