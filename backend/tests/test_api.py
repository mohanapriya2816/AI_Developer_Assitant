"""Step 8 HTTP tests. They need FastAPI + httpx, and are skipped if those are not installed.

The real Groq model is replaced by a fake one, and ALLOWED_REPO_ROOT points at a temp folder.
"""
import re

import pytest
from fakes import ScriptedLLM

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.api.deps import llm_dep, settings_dep  # noqa: E402
from app.config import load_settings  # noqa: E402
from app.llm.groq_client import LLMConfigError  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client(monkeypatch, sample_repo):
    monkeypatch.setenv("ALLOWED_REPO_ROOT", str(sample_repo.parent))
    app.dependency_overrides[settings_dep] = load_settings
    app.dependency_overrides[llm_dep] = lambda: ScriptedLLM()
    app.state.review_registry = None
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def repo(sample_repo):
    return str(sample_repo)


def snapshot_of(folder):
    return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_home_page_redirects_to_the_api_docs(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/docs"


def test_github_repo_without_token_is_refused_with_a_clear_message(client, monkeypatch):
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "")
    response = client.post("/api/repo/summary", json={"repo": "github:octocat/Hello-World"})
    assert response.status_code == 403
    assert "GITHUB_PERSONAL_ACCESS_TOKEN" in response.json()["detail"]


# ------------------------------------------------------------ connect + explore
def test_health_still_works(client):
    assert client.get("/health").json()["status"] == "ok"


def test_projects_lists_the_demo_repo(client, repo):
    body = client.get("/api/projects").json()
    assert body["root_configured"] is True
    assert [p["name"] for p in body["projects"]] == ["demo-repo"]
    assert body["projects"][0]["path"] == repo


def test_summary_returns_metadata_and_tree(client, repo):
    r = client.post("/api/repo/summary", json={"repo": repo})
    assert r.status_code == 200
    assert r.json()["name"] == "demo-repo" and "src/" in r.json()["tree"]


def test_folder_outside_allowed_root_is_forbidden(client, tmp_path_factory):
    outside = str(tmp_path_factory.mktemp("elsewhere"))
    for call in (
        client.post("/api/repo/summary", json={"repo": outside}),
        client.get("/api/repo/files", params={"repo": outside}),
        client.get("/api/repo/file", params={"repo": outside, "path": "x.py"}),
        client.post("/api/chat", json={"repo": outside, "question": "hi"}),
        client.post("/api/docs", json={"repo": outside}),
        client.post("/api/review/start", json={"repo": outside}),
    ):
        assert call.status_code == 403


def test_files_lists_root_and_subfolder(client, repo):
    root = client.get("/api/repo/files", params={"repo": repo}).json()["entries"]
    assert {"name": "src", "type": "dir", "path": "src"} in root
    sub = client.get("/api/repo/files", params={"repo": repo, "dir": "src"}).json()["entries"]
    assert {"name": "app.py", "type": "file", "path": "src/app.py"} in sub


def test_file_viewer_returns_clean_content(client, repo):
    body = client.get("/api/repo/file", params={"repo": repo, "path": "src/app.py"}).json()
    assert body["content"].startswith("def add(a, b):") and body["language"] == "Python"


def test_path_traversal_and_binary_files_are_rejected(client, repo):
    assert client.get("/api/repo/file", params={"repo": repo, "path": "../secret.txt"}).status_code == 400
    assert client.get("/api/repo/file", params={"repo": repo, "path": "src/logo.bin"}).status_code == 400
    assert client.get("/api/repo/files", params={"repo": repo, "dir": ".."}).status_code == 400


# ------------------------------------------------------------ AI routes
def test_chat_returns_answer_and_sources(client, repo):
    r = client.post("/api/chat", json={"repo": repo, "question": "How does divide work?"})
    assert r.status_code == 200
    assert r.json()["answer"] == "# Generated docs"         # the fake model's text
    assert "src/app.py" in r.json()["sources"]


def test_chat_validates_input(client, repo):
    assert client.post("/api/chat", json={"repo": repo, "question": ""}).status_code == 422
    assert client.post("/api/chat", json={"repo": repo, "question": "x" * 1001}).status_code == 422
    assert client.post("/api/chat", json={"question": "hi"}).status_code == 422


def test_explain_and_docs(client, repo):
    r = client.post("/api/explain", json={"repo": repo, "file": "src/app.py", "focus": "divide"})
    assert r.status_code == 200 and r.json()["file"] == "src/app.py" and r.json()["explanation"]
    d = client.post("/api/docs", json={"repo": repo})
    assert d.status_code == 200 and d.json()["markdown"].startswith("#")


def test_explain_unreadable_file_gives_friendly_400(client, repo):
    r = client.post("/api/explain", json={"repo": repo, "file": "src/logo.bin"})
    assert r.status_code == 400 and "Could not read that file" in r.json()["detail"]


def test_missing_groq_key_gives_503(client, repo):
    def no_key():
        raise LLMConfigError("GROQ_API_KEY is not set in backend/.env")

    app.dependency_overrides[llm_dep] = no_key
    r = client.post("/api/chat", json={"repo": repo, "question": "hi there"})
    assert r.status_code == 503 and "GROQ_API_KEY" in r.json()["detail"]


def test_groq_failure_gives_502_without_a_stack_trace(client, repo):
    class Failing:
        def with_structured_output(self, schema):
            class Runner:
                def invoke(self, messages):
                    raise ConnectionError("network down")
            return Runner()

    app.dependency_overrides[llm_dep] = lambda: Failing()
    r = client.post("/api/review/start", json={"repo": repo})
    assert r.status_code == 502 and "ConnectionError" in r.json()["detail"]
    assert "Traceback" not in r.text


# ------------------------------------------------------------ review workflow + approval
def test_review_pauses_then_approval_produces_report(client, repo, sample_repo):
    before = snapshot_of(sample_repo)
    started = client.post("/api/review/start", json={"repo": repo})
    assert started.status_code == 200
    first = started.json()
    assert re.fullmatch(r"[0-9a-f]{32}", first["thread_id"])
    assert first["status"] == "awaiting_approval" and first["report"] is None
    assert first["approval_request"]["read_only"] is True
    assert first["steps"] == ["analysis", "review", "suggestions"]
    assert first["analysis"]["purpose"] and first["plan"]["improvements"]

    thread = first["thread_id"]
    assert client.get(f"/api/review/{thread}").json()["status"] == "awaiting_approval"

    done = client.post(f"/api/review/{thread}/decision", json={"approved": True, "note": "go"})
    assert done.status_code == 200
    final = done.json()
    assert final["status"] == "completed" and "Reviewer note: go" in final["report"]
    assert "No source files were modified" in final["report"]
    assert snapshot_of(sample_repo) == before                        # repository untouched


def test_review_rejection_ends_without_report(client, repo):
    thread = client.post("/api/review/start", json={"repo": repo}).json()["thread_id"]
    r = client.post(f"/api/review/{thread}/decision", json={"approved": False})
    assert r.status_code == 200 and r.json()["status"] == "rejected" and r.json()["report"] is None


def test_deciding_twice_is_refused(client, repo):
    thread = client.post("/api/review/start", json={"repo": repo}).json()["thread_id"]
    assert client.post(f"/api/review/{thread}/decision", json={"approved": True}).status_code == 200
    again = client.post(f"/api/review/{thread}/decision", json={"approved": True})
    assert again.status_code == 409 and "not waiting" in again.json()["detail"]


def test_unknown_and_malformed_review_ids(client):
    unknown = "0" * 32
    assert client.get(f"/api/review/{unknown}").status_code == 404
    assert client.post(f"/api/review/{unknown}/decision", json={"approved": True}).status_code == 404
    assert client.get("/api/review/not-a-valid-id").status_code == 422
    assert client.post("/api/review/../decision", json={"approved": True}).status_code in (404, 405, 422)


def test_decision_body_is_validated(client, repo):
    thread = client.post("/api/review/start", json={"repo": repo}).json()["thread_id"]
    assert client.post(f"/api/review/{thread}/decision", json={}).status_code == 422
    assert client.post(f"/api/review/{thread}/decision",
                       json={"approved": True, "note": "x" * 1001}).status_code == 422


def test_registry_forgets_oldest_reviews():
    from app.api.deps import ReviewRegistry
    registry = ReviewRegistry(limit=2)
    for i in range(3):
        registry.add(f"{i:032x}", "repo")
    assert registry.repo_for(f"{0:032x}") is None and registry.repo_for(f"{2:032x}") == "repo"


# ------------------------------------------------------------ security
def test_cors_only_allows_the_frontend_origin(client):
    ok = client.get("/health", headers={"Origin": "http://localhost:5173"})
    bad = client.get("/health", headers={"Origin": "http://evil.example"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in bad.headers


def test_no_write_methods_exist(client, repo):
    for method in ("put", "delete", "patch"):
        assert getattr(client, method)("/api/chat").status_code == 405


def test_secrets_never_appear_in_responses(client, repo, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_verysecretvalue")
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "ghp_verysecretvalue")
    texts = [client.get("/health").text, client.get("/api/projects").text,
             client.post("/api/repo/summary", json={"repo": repo}).text,
             client.post("/api/review/start", json={"repo": repo}).text]
    for text in texts:
        assert "verysecretvalue" not in text
