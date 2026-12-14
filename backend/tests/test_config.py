from app.config import load_settings


def test_defaults_when_env_empty(monkeypatch):
    for key in ["GROQ_API_KEY", "GROQ_MODEL", "GITHUB_PERSONAL_ACCESS_TOKEN",
                "ALLOWED_REPO_ROOT", "BACKEND_PORT", "FRONTEND_ORIGIN"]:
        monkeypatch.delenv(key, raising=False)
    s = load_settings()
    assert s.groq_api_key == ""
    assert s.groq_model == "openai/gpt-oss-120b"
    assert s.port == 8000
    assert s.frontend_origin == "http://localhost:5173"
    assert not s.groq_configured
    assert not s.github_configured


def test_placeholder_values_count_as_unset(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "your_groq_api_key_here")
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "your_github_token_here")
    s = load_settings()
    assert not s.groq_configured
    assert not s.github_configured


def test_real_values_are_detected(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_fake_key_for_test")
    monkeypatch.setenv("ALLOWED_REPO_ROOT", str(tmp_path))
    s = load_settings()
    assert s.groq_configured
    assert s.filesystem_root_configured


def test_public_status_never_leaks_secrets(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_super_secret_value")
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "ghp_super_secret_value")
    status = load_settings().public_status()
    assert "gsk_super_secret_value" not in str(status)
    assert "ghp_super_secret_value" not in str(status)
    assert status["groq_configured"] is True
    assert status["github_configured"] is True


def test_is_allowed_repo(monkeypatch, tmp_path):
    root = tmp_path / "projects"
    (root / "my-app").mkdir(parents=True)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    monkeypatch.setenv("ALLOWED_REPO_ROOT", str(root))
    s = load_settings()
    assert s.is_allowed_repo(str(root))
    assert s.is_allowed_repo(str(root / "my-app"))
    assert not s.is_allowed_repo(str(outside))
    assert not s.is_allowed_repo(str(root / ".." / "elsewhere"))     # ../ trick
    assert not s.is_allowed_repo(str(root / "missing"))              # not a folder


def test_is_allowed_repo_is_false_when_root_not_configured(monkeypatch, tmp_path):
    monkeypatch.delenv("ALLOWED_REPO_ROOT", raising=False)
    assert not load_settings().is_allowed_repo(str(tmp_path))
