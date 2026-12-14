import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def test_health_ok():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert set(body) >= {"groq_configured", "github_configured", "filesystem_root_configured"}


def test_health_does_not_expose_secrets():
    text = client.get("/health").text.lower()
    assert "gsk_" not in text
    assert "ghp_" not in text
