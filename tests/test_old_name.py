"""The tool was called engram until 2026-12-21: what of the old name still works, and where the word may still stand."""
import io
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_plugin import call  # noqa: F401 - the wrapper fixture
from test_setup import _hook_settings, _setup, box  # noqa: F401 - the setup fixture
from test_shown import Session, notes  # noqa: F401 - the transcript fixture

from cogscribe import auto, journal, pending, shown, store, sweep
from cogscribe.cli import main
from cogscribe.state import state_dir

ROOT = Path(__file__).parent.parent
NOTE = "---\nname: a\ndescription: a note\ntype: project\n---\nbody\n"


def stop(monkeypatch, mem, sid="s1"):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"session_id": sid, "transcript_path": str(mem / "t.jsonl")})))
    return main(["pending", "add", "--dir", str(mem)])


# --- the state directory --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("have, want", [((), ".cogscribe"), ((".engram",), ".engram"), ((".cogscribe",), ".cogscribe"),
                                        ((".engram", ".cogscribe"), ".cogscribe")])
def test_a_store_keeps_the_directory_it_has(tmp_path, have, want):
    for d in have:
        (tmp_path / d).mkdir()
    assert state_dir(tmp_path) == tmp_path / want


def test_an_engram_file_is_no_state_directory(tmp_path):
    (tmp_path / ".engram").write_text("x")
    assert state_dir(tmp_path).name == ".cogscribe"


@pytest.mark.parametrize("old", [True, False])
def test_every_writer_uses_the_one_directory(env, monkeypatch, capsys, old):
    if old:
        (env.mem / ".engram").mkdir()
    monkeypatch.setattr(store, "Embedder", lambda: pytest.fail("no model here"))
    t = env.tmp / "s1.jsonl"
    t.write_text('{"type": "user", "timestamp": "2026-01-01T00:00:00Z", "message": {"role": "user", "content": "x"}}\n')
    pending.add(env.mem, "s1", str(t))
    assert journal.commit(env.mem, "s1") == "committed"
    with pending.progress_update(env.mem) as at:
        at["s1"] = {"offset": 1}
    sweep.ack(env.mem, ["a" * 64])
    shown.save(env.mem, {"session_id": "s1", "transcript_path": str(t)}, shown.State(0, None, frozenset()))
    store.resume_index(env.mem / "missing")
    with store._lock(env.mem):
        pass
    assert auto.maybe_spawn(env.mem, "s1") in ("nothing", "spawned", "busy", "recent")
    journal.record_error(state_dir(env.mem) / journal.ERROR_FILE, "boom", "journal")
    monkeypatch.setattr("sys.stdin", io.StringIO('{"prompt": "hi"}'))
    assert main(["hook", "--dir", str(env.mem)]) == 0 and "journal is OFF - boom" in capsys.readouterr().out
    name, other = (".engram", ".cogscribe") if old else (".cogscribe", ".engram")
    have = {p.name for p in (env.mem / name).iterdir()}
    assert have >= {"pending.json", "pending.lock", "curated.json", "git.lock", "sweep-acks.json", "shown", ".lock"}
    assert not (env.mem / other).exists()
    assert (env.mem / ".gitignore").read_text() == name + "/\n"
    assert ".engram" not in {Path(p).parts[0] for p in subprocess.run(
        ["git", "-C", str(env.mem), "ls-files"], capture_output=True, text=True).stdout.splitlines()}


def test_notes_are_never_read_from_either_state_directory(tmp_path):
    for d in (".engram", ".cogscribe"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "x.md").write_text(NOTE)
    assert list(store._iter_notes(tmp_path)) == [] and not journal._has_notes(tmp_path)


# --- the variables --------------------------------------------------------------------------------------------------

def test_the_old_kill_switch_still_stops_every_hook(env, monkeypatch, capsys):
    monkeypatch.setenv("ENGRAM_DISABLE", "1")
    assert stop(monkeypatch, env.mem) == 0 and pending.load(env.mem) == {} and not (env.mem / ".git").exists()
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert main(["hook", "--dir", str(env.mem)]) == 0 and capsys.readouterr() == ("", "")
    bad = {"tool_name": "Write", "tool_input": {"file_path": str(env.tmp / "memory" / "x.md"), "content": "---\nname: a\ndescription: b: c\n---\n"}}
    (env.tmp / "memory").mkdir()
    (env.tmp / "memory" / "MEMORY.md").write_text("")
    for value, rc in (("1", 0), ("0", 2)):
        monkeypatch.setenv("ENGRAM_DISABLE", value)
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(bad)))
        assert main(["check-note"]) == rc


def test_the_old_kill_switch_still_stops_the_plugin(call):  # noqa: F811
    assert call(["hook"], "exit 2", env={"ENGRAM_DISABLE": "1"}) == (0, "", "")
    assert call(["hook"], "echo on", env={"ENGRAM_DISABLE": "0"}) == (0, "on\n", "")


def test_engram_auto_0_still_stops_the_trigger(env, monkeypatch):
    monkeypatch.setenv("ENGRAM_AUTO", "0")
    assert auto.maybe_spawn(env.mem, "s1") == "off"
    monkeypatch.setenv("ENGRAM_AUTO", "1")
    assert auto.maybe_spawn(env.mem, "s1") == "nothing"


def test_a_session_of_an_old_curator_is_not_queued(env, monkeypatch):
    monkeypatch.setenv("ENGRAM_CURATOR", "1")
    assert stop(monkeypatch, env.mem) == 0 and pending.load(env.mem) == {}


def test_other_old_variables_are_not_read_and_setup_names_them(box, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setenv("ENGRAM_AUTO_IDLE_S", "7")
    assert auto.knob("COGSCRIBE_AUTO_IDLE_S") == 1800
    monkeypatch.setenv("ENGRAM_AUTO", "0")
    box.user.write_text(json.dumps({"env": {"ENGRAM_RELEVANCE_FLOOR": "0.4", "ENGRAM_DISABLE": "0", "X": "1"}}))
    rc, _, out = _setup(capsys, "--no-plugin")
    assert rc == 0 and re.findall(r"note: (ENGRAM_\w+) .* (COGSCRIBE_\w+)", out) == [
        ("ENGRAM_AUTO_IDLE_S", "COGSCRIBE_AUTO_IDLE_S"), ("ENGRAM_RELEVANCE_FLOOR", "COGSCRIBE_RELEVANCE_FLOOR")]


@pytest.mark.parametrize("args", [("--no-plugin",), ()])
def test_an_unreadable_settings_file_hides_no_old_variable_of_the_others(box, capsys, args):  # noqa: F811
    box.user.write_text(json.dumps({"env": {"ENGRAM_RELEVANCE_FLOOR": "0.4"}}))
    bad = box.project / ".claude" / "settings.local.json"
    bad.write_text("{")
    if not args:  # the hooks step is content with the managed hooks and reads no user file
        box.managed.write_text(json.dumps({"allowManagedHooksOnly": True, **json.loads(_hook_settings("cogscribe hook"))}))
    rc, _, out = _setup(capsys, *args)
    assert rc == 0 and "note: ENGRAM_RELEVANCE_FLOOR is set" in out
    assert re.search(rf"note: .*{re.escape(str(bad))}", out)


# --- recall already in a session --------------------------------------------------------------------------------------

def test_lines_printed_under_the_old_header_are_not_repeated(tmp_path, monkeypatch, capsys, notes):  # noqa: F811
    s = Session(tmp_path, monkeypatch, capsys)
    s.answer()
    first = s.hook()  # leaves the state the next prompt starts from, as the old version did
    assert first.startswith("cogscribe semantic recall (")
    s.prompt(first.replace("cogscribe semantic", "engram semantic"))
    s.answer()
    assert s.hook() == ""


# --- setup ------------------------------------------------------------------------------------------------------------

def link(box, target="cogscribe"):  # noqa: F811
    (box.root / "bin" / "engram").symlink_to(target)


@pytest.mark.parametrize("form", ["engram hook", "{bin}/engram hook", '"{bin}/engram" hook', "~/.local/bin/engram hook",
                                  "ENGRAM_DISABLE=0 engram hook -k 5", 'sh -c "engram hook"',
                                  '"$HOME"/.local/bin/engram hook', '"${{HOME}}/.local/bin/engram" hook',
                                  'sh -c \'"$HOME"/.local/bin/engram hook\''])
def test_hooks_through_our_link_count_as_registered(box, capsys, form):  # noqa: F811
    link(box)
    home_bin = Path.home() / ".local" / "bin"
    home_bin.mkdir(parents=True, exist_ok=True)
    (home_bin / "engram").symlink_to(box.root / "bin" / "cogscribe")
    box.user.write_text(_hook_settings(form.format(bin=box.root / "bin")))
    rc, line, _ = _setup(capsys)
    assert rc == 0 and box.calls() == [] and line["hooks"].startswith(
        f"skipped: hooks already registered in {box.user} - old name engram in {box.user}, works through the link; "
        "replace it by cogscribe")


@pytest.mark.parametrize("path", [True, False])
def test_another_tool_called_engram_is_not_ours(box, capsys, path):  # noqa: F811
    other = box.root / ("elsewhere" if path else "bin") / "engram"
    other.parent.mkdir(exist_ok=True)
    other.write_text("#!/bin/sh\n")
    other.chmod(0o755)
    if path:  # our link is on PATH, but the entry names the other one
        link(box)
    box.user.write_text(_hook_settings(f"{other} hook" if path else "engram hook"))
    rc, line, _ = _setup(capsys)
    assert rc == 0 and line["hooks"] == "ok (plugin cogscribe@cogscribe)"


def script(exe, module="engram.cli"):  # as uv and pip write a tool's command
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text(f"#!/x/python\nimport sys\nfrom {module} import main\n")
    exe.chmod(0o755)


@pytest.mark.parametrize("on_path", ["nothing", "link", "foreign"])
@pytest.mark.parametrize("form", ["uv run --project /src/engram engram hook --dir /m", "{root}/src/.venv/bin/engram hook"])
def test_hooks_of_an_old_checkout_fail_the_step(box, capsys, form, on_path):  # noqa: F811
    script(box.root / "src" / ".venv" / "bin" / "engram")
    if on_path == "link":
        link(box)
    elif on_path == "foreign":
        script(box.root / "bin" / "engram", "other")
    box.user.write_text(_hook_settings(form.format(root=box.root)))
    rc, line, _ = _setup(capsys)
    assert rc == 1 and "still runs this tool's old version" in line["hooks"] and box.calls() == []


UNRESOLVED = ["$NOT_SET_HERE/bin/engram hook", "$(brew --prefix)/bin/engram hook", ".venv/bin/engram hook",
              "$HOME/$NOT_SET_HERE/bin/engram hook", "/opt/$(uname)/bin/engram hook", "/opt/`uname`/bin/engram hook",
              "$(dirname /a/b)/bin/engram hook", '"/opt/${NOT_SET_HERE:-x y}/bin/engram" hook', "/opt/*/bin/engram hook"]


@pytest.mark.parametrize("form", UNRESOLVED)
def test_a_managed_hook_that_cannot_be_resolved_is_named_where_only_managed_hooks_run(box, capsys, form):  # noqa: F811
    box.managed.write_text(json.dumps({"allowManagedHooksOnly": True, **json.loads(_hook_settings(form))}))
    rc, line, out = _setup(capsys)
    assert rc == 1 and "an administrator must register Cogscribe" in line["hooks"]
    assert out.count("cannot be checked") == 1 and re.search(rf"note: {re.escape(str(box.managed))} calls \S.*/engram", out)


@pytest.mark.parametrize("folder", ["Bob's tools", 'the "new" one', "costs $5"])
def test_a_quoted_path_is_taken_as_the_shell_does(box, capsys, folder):  # noqa: F811
    exe = box.root / folder / "engram"
    exe.parent.mkdir()
    exe.symlink_to(box.root / "bin" / "cogscribe")
    q = "'" if '"' in folder or "$" in folder else '"'
    box.user.write_text(_hook_settings(f"{q}{exe}{q} hook"))
    rc, line, out = _setup(capsys)
    assert rc == 0 and "works through the link" in line["hooks"] and "cannot be checked" not in out


@pytest.mark.parametrize("form", UNRESOLVED)
def test_a_hook_that_cannot_be_resolved_is_named_not_judged(box, capsys, form):  # noqa: F811
    link(box)  # PATH's engram is ours, and says nothing about the one in the hook
    box.user.write_text(_hook_settings(form))
    rc, line, out = _setup(capsys)
    assert rc == 0 and line["hooks"] == "ok (plugin cogscribe@cogscribe)"
    assert out.count("cannot be checked") == 1 and str(box.user) in out and "/bin/engram" in out


@pytest.mark.parametrize("form", ["engram hook", "~/.local/bin/engram hook", "{bin}/engram hook", '"$HOME"/.local/bin/engram hook'])
def test_hooks_that_call_a_removed_engram_fail_the_step(box, capsys, form):  # noqa: F811
    box.user.write_text(_hook_settings(form.format(bin=box.root / "bin")))
    rc, line, _ = _setup(capsys)
    assert rc == 1 and str(box.user) in line["hooks"] and "engram, which is not installed" in line["hooks"]
    assert box.calls() == []


def test_another_uv_tool_called_engram_is_not_ours(box, capsys):  # noqa: F811
    script(box.root / "uv" / "tools" / "engram" / "bin" / "engram", "other")
    link(box, box.root / "uv" / "tools" / "engram" / "bin" / "engram")
    box.user.write_text(_hook_settings("engram hook"))
    rc, line, _ = _setup(capsys)
    assert rc == 0 and line["hooks"] == "ok (plugin cogscribe@cogscribe)"


def test_hooks_of_the_old_version_fail_the_step(box, capsys):  # noqa: F811
    exe = box.root / "uv" / "tools" / "engram" / "bin" / "engram"
    script(exe)
    link(box, exe)
    box.user.write_text(_hook_settings("engram hook"))
    rc, line, _ = _setup(capsys)
    assert rc == 1 and "uv tool uninstall engram" in line["hooks"] and box.calls() == []


def test_a_hook_under_both_names_fails_the_step(box, capsys):  # noqa: F811
    link(box)
    box.managed.write_text(_hook_settings("cogscribe hook"))
    box.user.write_text(_hook_settings("engram hook"))
    rc, line, _ = _setup(capsys, "--check")
    assert rc == 1 and "`hook` is registered twice" in line["hooks"] and str(box.user) in line["hooks"]


@pytest.mark.parametrize("owner, rc", [("greenclaw", 1), ("Gentleman Programming", 0), (None, 0)])
def test_the_old_plugin_fails_the_step_only_when_it_is_ours(box, capsys, monkeypatch, owner, rc):  # noqa: F811
    market = box.root / "market" / ".claude-plugin" / "marketplace.json"
    market.parent.mkdir(parents=True)
    if owner:
        market.write_text(json.dumps({"name": "engram", "owner": {"name": owner}}))
    f = box.root / "bin" / "claude"
    row, market_list = {"name": "engram", "installLocation": str(market.parent.parent)}, 'print(json.dumps([{"name": "cogscribe"}]'
    assert market_list in f.read_text()
    f.write_text(f.read_text().replace(market_list, f'print(json.dumps([{json.dumps(row)}] + ([{{"name": "cogscribe"}}]')
                 .replace('if state["market"] else []))', 'if state["market"] else [])))'))
    box.user.write_text(json.dumps({"enabledPlugins": {"engram@engram": True}}))
    got, line, out = _setup(capsys)
    assert got == rc
    if rc:
        assert "claude plugin uninstall engram@engram" in line["hooks"] and box.calls() == []
        assert "claude plugin marketplace remove engram" in line["hooks"]
    else:
        assert "uninstall engram" not in out and line["hooks"] == "ok (plugin cogscribe@cogscribe)"
        assert (str(market) in out and "runs twice" in out) == (owner is None)


# --- the maintainer's script and the benchmark ----------------------------------------------------------------------

@pytest.fixture
def reinstall(tmp_path):
    """Run reinstall.sh with fake uv and git (git fails, which ends a run that got past the check) under HOME=`home`."""
    if not shutil.which("zsh"):
        pytest.skip("needs zsh")
    (tmp_path / "real" / "bin").mkdir(parents=True)
    (tmp_path / "path").mkdir()
    (tmp_path / "link").symlink_to("real")
    uv = tmp_path / "path" / "uv"
    uv.write_text('#!/bin/sh\n[ "$3" = --bin ] && echo "$HOME/bin" || echo "$HOME/tools"\n')
    git = tmp_path / "path" / "git"
    git.write_text(f"#!/bin/sh\ntouch {tmp_path}/passed\nexit 1\n")
    for f in (uv, git):
        f.chmod(0o755)

    def run(home):
        r = subprocess.run(["zsh", str(ROOT / "scripts" / "reinstall.sh")], capture_output=True, text=True,
                           env={"HOME": str(tmp_path / home), "PATH": f"{tmp_path / 'path'}:/usr/bin:/bin"})
        assert r.returncode == 1
        return (tmp_path / "passed").exists(), r.stderr
    return run


@pytest.mark.parametrize("how", ["file", "link", "uv tool"])
def test_reinstall_refuses_a_foreign_engram_before_any_change(tmp_path, reinstall, how):
    home = tmp_path / "real"
    exe = home / {"file": "bin", "link": "Cellar", "uv tool": "tools/engram/bin"}[how] / "engram"
    script(exe, "other")
    if how != "file":
        (home / "bin" / "engram").symlink_to(exe)
    passed, err = reinstall("real")
    assert not passed and "another program; nothing was changed" in err


@pytest.mark.parametrize("home, target", [("real", "{real}/tools/engram/bin/engram"), ("link", "{real}/tools/engram/bin/engram"),
                                          ("real", "../tools/engram/bin/engram"), ("real", "cogscribe"),
                                          ("real", "{real}/bin/cogscribe")])
def test_reinstall_knows_its_own_engram_however_it_is_linked(tmp_path, reinstall, home, target):
    real = tmp_path / "real"
    script(real / "tools" / "engram" / "bin" / "engram")
    script(real / "bin" / "cogscribe", "cogscribe.cli")
    (real / "bin" / "engram").symlink_to(target.format(real=real))
    passed, err = reinstall(home)
    assert passed, err


def test_the_benchmark_refuses_a_commit_after_the_rename():
    r = subprocess.run([sys.executable, str(ROOT / "bench" / "value" / "run.py"), "build"], capture_output=True, text=True)
    assert r.returncode == 1 and r.stderr.count("\n") == 1 and "HEAD holds no src/engram" in r.stderr


@pytest.mark.parametrize("ref", ["no-such-branch", "0123456789012345678901234567890123456789"])
def test_the_benchmark_shows_gits_reason_for_an_unknown_commit(ref):
    r = subprocess.run([sys.executable, str(ROOT / "bench" / "value" / "run.py"), "build", "--engram", ref],
                       capture_output=True, text=True)
    assert r.returncode == 1 and "fatal: " in r.stderr and "src/engram" not in r.stderr.splitlines()[-1]


# --- where the word may still stand ----------------------------------------------------------------------------------

HISTORY = ("bench/value/", "bench/clbench/", "docs/research/", "tests/test_old_name.py")  # measured, or about the old name
ALLOWED = {  # file -> what a line holding the word must match
    "src/cogscribe/state.py": r"called engram|\.engram|ENGRAM_|\"ENGRAM\"",
    "src/cogscribe/shown.py": r"OLD_HEADER",
    "src/cogscribe/auto.py": r'get\("ENGRAM_AUTO"\)',
    "src/cogscribe/hooks/run.sh": r"ENGRAM_DISABLE",
    "src/cogscribe/setup.py": None,  # finds and names the old hooks, plugin, tool and variables
    "scripts/reinstall.sh": None,  # replaces the old tool
    "tests/conftest.py": r"ENGRAM_(DISABLE|AUTO|CURATOR)",
    ".gitignore": r"\.engram",
    "README.md": r"installed engram|engram evolve|\.engram|ENGRAM_DISABLE",
    "CLAUDE.md": r"engram evolve|until 2026-12-21",
    "PLAN.md": r"engram evolve",
    "bench/longmemeval/README.md": r"called engram until 2026-12-21",
}


def test_the_old_name_stands_only_where_it_must():
    files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, text=True, check=True).stdout
    wrong, used = [], set()
    for f in filter(None, files.split("\0")):
        if f.startswith(HISTORY):
            continue
        if "engram" in f.lower():
            wrong.append(f)
        p = ROOT / f
        if p.is_symlink() or not p.is_file():
            continue
        for n, ln in enumerate(p.read_bytes().decode("utf-8", "replace").splitlines(), 1):
            if "engram" in ln.lower():
                used.add(f)
                if f not in ALLOWED or not re.search(ALLOWED[f] or "", ln):
                    wrong.append(f"{f}:{n}: {ln.strip()[:120]}")
    assert not wrong, "\n".join(wrong)
    assert used == set(ALLOWED)
