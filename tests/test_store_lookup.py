"""Which memory store a session gets: the main repository root's, from any subdirectory, worktree or later cd
(Claude Code's own rule, probed on 2.1.353). Real git repositories; no model."""
import io
import json
import os
import subprocess

import pytest

from cogscribe import pending
from cogscribe.cli import _main_root, _slug, _store_of, default_memory_dir, main
from cogscribe.store import Hit

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=always"]


def git(d, *args):
    subprocess.run([*GIT, *args], cwd=d, check=True, capture_output=True)


def repo(d):
    d.mkdir(parents=True)
    git(d, "init", "-q")
    git(d, "commit", "-q", "--allow-empty", "-m", "i")
    return d


@pytest.fixture(scope="module")
def trees(tmp_path_factory):
    """One main repository with every kind of directory a session can start in."""
    w = tmp_path_factory.mktemp("w").resolve()
    lib, r = repo(w / "lib"), repo(w / "main")
    git(r, "submodule", "add", "-q", str(lib), "vendor/lib")
    git(r, "commit", "-q", "-m", "s")
    for i, wt in enumerate((r / ".worktrees/x", r / ".claude/worktrees/x", w / "outside-wt")):
        git(r, "worktree", "add", "-q", str(wt), "-b", f"b{i}")
        (wt / "sub").mkdir()
    (r / "src/deep").mkdir(parents=True)
    repo(r / "nested")
    (r / "nested/in").mkdir()
    repo(w / "other")
    (w / "plain/dir").mkdir(parents=True)
    git(w, "clone", "-q", "--bare", str(lib), "bare.git")
    git(w / "bare.git", "worktree", "add", "-q", str(w / "bare-wt"), "-b", "b")
    return w


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("COGSCRIBE_AUTO", "0")
    return tmp_path / "home"


def store_for(path, projects):
    d = projects / _slug(str(path)) / "memory"
    d.mkdir(parents=True)
    return d


OF_MAIN = ["main", "main/src/deep", "main/.worktrees/x", "main/.worktrees/x/sub", "main/.claude/worktrees/x",
           "main/.claude/worktrees/x/sub", "outside-wt", "outside-wt/sub"]


@pytest.mark.parametrize("start, root", [
    *((s, "main") for s in OF_MAIN),
    ("main/.claude/worktrees/removed/sub", "main"),  # a deleted worktree: its parents still lead there
    ("main/vendor/lib", "main/vendor/lib"), ("main/nested/in", "main/nested"), ("plain/dir", "plain/dir"),
    ("bare-wt", "bare.git"),
])
def test_main_root(trees, start, root):
    assert _main_root(str(trees / start)) == str(trees / root)


def test_lookup_starts_no_process(trees, home, monkeypatch):
    d = store_for(trees / "main", home / ".claude/projects")

    def no(*a, **k):
        raise AssertionError("a process was started")

    for name in ("fork", "posix_spawn", "posix_spawnp", "system", "popen"):
        monkeypatch.setattr(os, name, no)
    monkeypatch.setattr(subprocess, "Popen", no)
    assert default_memory_dir(trees / "main/src/deep") == default_memory_dir(trees / "outside-wt") == d


@pytest.mark.parametrize("gitfile", ["gitdir: {main}/.git", "gitdir: {main}/.git/worktrees/x", "gitdir: ./fake",
                                     "junk", ""])
def test_a_forged_gitfile_never_reaches_another_projects_store(trees, tmp_path, gitfile):
    d = tmp_path / "unpacked"
    (d / "fake").mkdir(parents=True)
    (d / "fake/commondir").write_text(str(trees / "main/.git"))
    (d / "fake/gitdir").write_text(str(d / ".git"))
    (d / ".git").write_text(gitfile.format(main=trees / "main"))
    assert _main_root(str(d)) == str(d.resolve())


@pytest.mark.parametrize("path, name", [
    ("/p/my.app_v2", "-p-my-app-v2"),
    ("/p/и\u0306od", "-p--od"),  # NFD is composed first
    ("/p/e\U0001f600x", "-p-e--x"),  # UTF-16 units, as JavaScript counts
])
def test_slug_matches_claude_code(path, name):
    assert _slug(path) == name


def test_slug_of_a_long_path_is_cut_and_hashed():
    a, b = _slug("/p/" + "l" * 250), _slug("/p/" + "l" * 251)
    assert a[:201] == b[:201] == "-p-" + "l" * 197 + "-" and a != b
    assert _slug("/" + "a" * 199) == "-" + "a" * 199  # exactly 200: whole


def test_root_store_wins_and_a_raw_store_still_works(trees, home):
    projects = home / ".claude/projects"
    raw = store_for(trees / "main/src/deep", projects)
    assert default_memory_dir(trees / "main/src/deep") == raw  # only the raw one exists: as before
    root = store_for(trees / "main", projects)
    assert default_memory_dir(trees / "main/src/deep") == root


def test_config_dir_and_project_dir_name(trees, home, tmp_path, monkeypatch):
    store_for(trees / "main", home / ".claude/projects")
    cfg = tmp_path / "cfg"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    assert default_memory_dir(trees / "main") is None  # ~/.claude is not consulted any more
    d = store_for(trees / "main", cfg / "projects")
    assert default_memory_dir(trees / "main/src/deep") == d == _store_of(d / "a.md")
    monkeypatch.setenv("CLAUDE_CODE_PROJECT_DIR_NAME", "not/valid")
    assert default_memory_dir(trees / "main") == d  # Claude Code ignores an invalid name
    monkeypatch.setenv("CLAUDE_CODE_PROJECT_DIR_NAME", "work")
    assert default_memory_dir(trees / "main") is None
    (cfg / "projects/work/memory").mkdir(parents=True)
    assert default_memory_dir(trees / "other") == cfg / "projects/work/memory"
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    assert default_memory_dir(trees / "main") == home / ".claude/projects" / d.parent.name / "memory"


# --- the hooks ---------------------------------------------------------------------------------------------------

def stores_hit(monkeypatch, capsys, cwd, project_dir=None):
    """(the store cogscribe hook recalls from, the store pending add queues in), run in and with JSON cwd = cwd."""
    from cogscribe import store

    monkeypatch.chdir(cwd)
    if project_dir:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project_dir))
    monkeypatch.setattr(store, "recall", lambda d, *a, **k: [Hit("n", "d", "project", str(d), 1.0, 1.0)])
    payload = {"prompt": "a long enough prompt here", "cwd": str(cwd), "session_id": "s", "transcript_path": "/t"}
    capsys.readouterr()
    for cmd in (["hook"], ["pending", "add"]):
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
        assert main(cmd) == 0
    out = capsys.readouterr().out
    queued = [d for d in home_stores() if "s" in pending.load(d)]
    for d in queued:
        pending.clear(d)
    return out, queued


def home_stores():
    from pathlib import Path

    return sorted((Path.home() / ".claude/projects").glob("*/memory"))


@pytest.mark.parametrize("cwd", OF_MAIN)
def test_hooks_use_the_main_store_from_every_directory(trees, home, monkeypatch, capsys, cwd):
    d = store_for(trees / "main", home / ".claude/projects")
    out, queued = stores_hit(monkeypatch, capsys, trees / cwd)
    assert f"({d})" in out and queued == [d]


@pytest.mark.parametrize("start", ["main", "main/src/deep", "outside-wt"])
@pytest.mark.parametrize("cwd", ["main/vendor/lib", "main/nested/in", "other", "plain/dir"])
def test_a_session_keeps_its_store_after_cd(trees, home, monkeypatch, capsys, start, cwd):
    projects = home / ".claude/projects"
    d = store_for(trees / "main", projects)
    for other in ("main/vendor/lib", "main/nested", "other", "plain/dir"):
        store_for(trees / other, projects)
    out, queued = stores_hit(monkeypatch, capsys, trees / cwd, project_dir=trees / start)
    assert f"({d})" in out and queued == [d]


@pytest.mark.parametrize("cwd, root", [("main/vendor/lib", "main/vendor/lib"), ("main/nested/in", "main/nested"),
                                       ("plain/dir", "plain/dir")])
def test_a_session_started_in_its_own_root_uses_that_store(trees, home, monkeypatch, capsys, cwd, root):
    store_for(trees / "main", home / ".claude/projects")
    d = store_for(trees / root, home / ".claude/projects")
    out, queued = stores_hit(monkeypatch, capsys, trees / cwd, project_dir=trees / cwd)
    assert f"({d})" in out and queued == [d]


def test_hook_json_cwd_is_used_without_claude_project_dir(trees, home, monkeypatch, capsys):
    d = store_for(trees / "main", home / ".claude/projects")
    monkeypatch.chdir(trees / "plain")
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(
        {"session_id": "s", "transcript_path": "/t", "cwd": str(trees / "main/src")})))
    assert main(["pending", "add"]) == 0
    assert "s" in pending.load(d)


def test_hooks_create_no_store(trees, home, monkeypatch, capsys):
    (home / ".claude/projects" / _slug(str(trees / "main"))).mkdir(parents=True)
    out, queued = stores_hit(monkeypatch, capsys, trees / "main")
    assert out == "" and queued == [] and home_stores() == []
