import json

import pytest

from app.mcp_server import repo_tools as rt


def test_list_directory_hides_ignored_folders(sample_repo):
    out = rt.list_directory(sample_repo)
    assert "[FILE] README.md" in out
    assert "[DIR]  src/" in out
    assert "node_modules" not in out


def test_read_file_numbers_lines_and_supports_ranges(sample_repo):
    out = rt.read_file(sample_repo, "src/app.py")
    assert out.startswith("1: def add(a, b):")
    part = rt.read_file(sample_repo, "src/app.py", start_line=5, end_line=6)
    assert part.splitlines()[0].startswith("5: def divide")
    assert len(part.splitlines()) == 2


def test_read_binary_file_is_refused(sample_repo):
    with pytest.raises(rt.RepoError, match="Binary"):
        rt.read_file(sample_repo, "src/logo.bin")


@pytest.mark.parametrize("bad", ["../secret.txt", "src/../../secret.txt", "/etc/passwd", "a\x00b"])
def test_path_escape_is_blocked(sample_repo, bad):
    with pytest.raises(rt.RepoError):
        rt.read_file(sample_repo, bad)


def test_symlink_escape_is_blocked(sample_repo, tmp_path):
    link = sample_repo / "sneaky.txt"
    try:
        link.symlink_to(tmp_path / "secret.txt")
    except OSError:
        pytest.skip("symlinks not supported here")
    with pytest.raises(rt.RepoError, match="outside"):
        rt.read_file(sample_repo, "sneaky.txt")


def test_search_finds_matches_and_skips_ignored(sample_repo):
    out = rt.search_code(sample_repo, "todo")
    assert "src/app.py:6:" in out
    assert "node_modules" not in out


def test_search_glob_filter(sample_repo):
    assert "No matches" in rt.search_code(sample_repo, "greet", file_glob="*.py")
    assert "utils.js:1" in rt.search_code(sample_repo, "greet", file_glob="*.js")


def test_search_empty_query_rejected(sample_repo):
    with pytest.raises(rt.RepoError):
        rt.search_code(sample_repo, "   ")


def test_analyze_structure(sample_repo):
    data = json.loads(rt.analyze_structure(sample_repo))
    assert data["name"] == "demo-repo"
    assert data["languages"]["Python"] == 1
    assert data["languages"]["JavaScript"] == 1
    assert "README.md" in data["key_files"]
    assert "requirements.txt" in data["key_files"]
    assert not any("node_modules" in line for line in data["tree"])
    assert data["total_code_lines"] > 0


def test_tools_never_modify_files(sample_repo):
    before = {p: p.read_bytes() for p in sample_repo.rglob("*") if p.is_file()}
    rt.list_directory(sample_repo)
    rt.read_file(sample_repo, "README.md")
    rt.search_code(sample_repo, "def")
    rt.analyze_structure(sample_repo)
    after = {p: p.read_bytes() for p in sample_repo.rglob("*") if p.is_file()}
    assert before == after


def test_list_code_files_sorts_non_tests_first_and_skips_ignored(sample_repo):
    (sample_repo / "tests").mkdir()
    (sample_repo / "tests" / "test_app.py").write_text("def test_x():\n    assert True\n" * 10)
    files = json.loads(rt.list_code_files(sample_repo, limit=10))
    paths = [f["path"] for f in files]
    assert "src/app.py" in paths and "src/utils.js" in paths
    assert "src/logo.bin" not in paths and not any("node_modules" in p for p in paths)
    assert paths[-1] == "tests/test_app.py" and files[-1]["is_test"] is True
    assert files[0]["lines"] >= files[1]["lines"]          # biggest non-test first


def test_list_code_files_limit(sample_repo):
    assert len(json.loads(rt.list_code_files(sample_repo, limit=1))) == 1


def test_versioned_virtualenv_folders_are_ignored(tmp_path):
    (tmp_path / ".venv312" / "Lib").mkdir(parents=True)
    (tmp_path / ".venv312" / "Lib" / "junk.py").write_text("x = 1\n")
    (tmp_path / "app.py").write_text("print(1)\n")
    files = [rel for rel, _ in rt._walk(tmp_path)]
    assert files == ["app.py"]
    assert ".venv312" not in rt.list_directory(tmp_path, ".")
