import pytest


@pytest.fixture
def sample_repo(tmp_path):
    """A small fake repository used by the tests."""
    repo = tmp_path / "demo-repo"
    (repo / "src").mkdir(parents=True)
    (repo / "node_modules" / "junk").mkdir(parents=True)
    (repo / "README.md").write_text("# Demo\nA tiny demo project.\n")
    (repo / "requirements.txt").write_text("flask\n")
    (repo / "src" / "app.py").write_text(
        "def add(a, b):\n    return a + b\n\n\ndef divide(a, b):\n    return a / b  # TODO: handle zero\n"
    )
    (repo / "src" / "utils.js").write_text("export const greet = (n) => `hi ${n}`;\n")
    (repo / "src" / "logo.bin").write_bytes(b"\x00\x01\x02binary")
    (repo / "node_modules" / "junk" / "ignored.js").write_text("TODO should never be found\n")
    (tmp_path / "secret.txt").write_text("outside the repo")
    return repo
