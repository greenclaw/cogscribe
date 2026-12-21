"""`cogscribe setup`: each step's line and exit code, with a scripted `claude` (its calls logged) and a fixture HOME."""
import json
import plistlib
import subprocess
import sys
from pathlib import Path

import pytest

from cogscribe import embed, setup
from cogscribe.cli import main

CLAUDE = """#!{py}
import json, sys
from pathlib import Path
d = Path({d!r})
args = sys.argv[1:]
with (d / "calls").open("a") as f:
    f.write(" ".join(args) + "\\n")
state = json.loads((d / "state").read_text())
if args == ["plugin", "list", "--json"]:
    on = state["plugin"]
    print(json.dumps([{{"id": "x@builtin", "scope": "user", "enabled": True}}]
                     + ([{{"id": "cogscribe@cogscribe", "scope": "user", "enabled": on}}] if on is not None else [])))
elif args == ["plugin", "marketplace", "list", "--json"]:
    print(json.dumps([{{"name": "cogscribe"}}] if state["market"] else []))
elif state.get("fail"):
    print("Progress...")
    sys.exit("network\\nunreachable")
elif args[1:3] == ["marketplace", "add"]:
    state["market"] = True
elif args[1] == "install":
    state["plugin"] = True
(d / "state").write_text(json.dumps(state))
"""
READS = {"plugin list --json", "plugin marketplace list --json"}


class Box:
    def __init__(self, root):
        self.root, self.home, self.project = root, root / "home", root / "project"
        self.user = self.home / ".claude" / "settings.json"
        self.managed = root / "managed" / "managed-settings.json"
        for d in (self.user.parent, self.project / ".claude", self.managed.parent, root / "bin"):
            d.mkdir(parents=True)
        self.claude(plugin=None, market=False)

    def claude(self, **state):
        (self.root / "state").write_text(json.dumps({"plugin": None, "market": False, **state}))
        f = self.root / "bin" / "claude"
        f.write_text(CLAUDE.format(py=sys.executable, d=str(self.root)))
        f.chmod(0o755)

    def cogscribe(self, body):
        f = self.root / "bin" / "cogscribe"
        f.write_text("#!/bin/sh\n" + body + "\n")
        f.chmod(0o755)

    def calls(self, writes=True):
        p = self.root / "calls"
        got = p.read_text().splitlines() if p.exists() else []
        p.unlink(missing_ok=True)
        return [c for c in got if not writes or c not in READS]


@pytest.fixture
def box(tmp_path, monkeypatch):
    b = Box(tmp_path)
    monkeypatch.setenv("HOME", str(b.home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("COGSCRIBE_DISABLE", raising=False)
    monkeypatch.setenv("PATH", f"{b.root / 'bin'}:/usr/bin:/bin")
    monkeypatch.chdir(b.project)
    monkeypatch.setattr(setup, "_managed_files", lambda: [b.managed])
    monkeypatch.delenv("COGSCRIBE_EMBED_REPO", raising=False)
    monkeypatch.setattr(embed, "MODELS", (embed.INT8,))
    monkeypatch.setattr(embed, "_chosen", {})
    monkeypatch.setattr(embed, "model_available", lambda: True)
    monkeypatch.setattr(embed, "download", lambda m: pytest.fail("downloaded"))
    b.cogscribe('cat >/dev/null; echo "- [project] setup-probe-harbor — x (y)"')
    return b


def _setup(capsys, *flags):
    rc = main(["setup", *flags])
    out = capsys.readouterr().out
    return rc, {ln.split(": ", 1)[0]: ln.split(": ", 1)[1] for ln in out.splitlines() if ": " in ln}, out


def _hook_settings(command, event="UserPromptSubmit", **entry):
    return json.dumps({"hooks": {event: [{"hooks": [{"type": "command", "command": command, **entry}]}]}})


def test_first_run_installs_second_run_only_refreshes(box, capsys):
    rc, line, out = _setup(capsys)
    assert rc == 0 and line["model"] == "ok (int8, Xenova/bge-m3)" and line["path"] == "ok"
    assert line["hooks"] == "ok (plugin cogscribe@cogscribe)" and line["self-test"].startswith("ok (")
    assert box.calls() == ["plugin marketplace add greenclaw/cogscribe", "plugin install cogscribe@cogscribe"]
    assert "new Claude Code session" in out and "COGSCRIBE_AUTO=0" in out and "Uninstall:" in out
    before = box.user.parent.stat().st_mtime_ns, (box.root / "state").read_text()
    rc, line, _ = _setup(capsys)
    assert rc == 0 and line["hooks"] == "ok (plugin cogscribe@cogscribe)"
    assert box.calls() == ["plugin marketplace update cogscribe", "plugin update cogscribe@cogscribe"]
    assert before == (box.user.parent.stat().st_mtime_ns, (box.root / "state").read_text())
    assert not box.user.exists()  # setup itself never writes a settings file


def test_a_disabled_plugin_is_turned_on_again(box, capsys):
    box.claude(plugin=False, market=True)
    rc, line, _ = _setup(capsys, "--check")
    assert rc == 1 and "is disabled; run: cogscribe setup" in line["hooks"] and box.calls() == []
    assert _setup(capsys)[0] == 0
    assert box.calls() == ["plugin marketplace update cogscribe", "plugin install cogscribe@cogscribe"]


FORMS = ["cogscribe hook", "/Users/x/.local/bin/cogscribe hook", "~/.local/bin/cogscribe hook", '"/Users/a b/bin/cogscribe" hook',
         "uv run --project /abs/path/to/cogscribe cogscribe hook --dir /m", "COGSCRIBE_RELEVANCE_FLOOR=0.4 cogscribe hook -k 5"]


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("where", ["user", "managed", "project", "local"])
def test_a_registered_hook_means_no_plugin(box, capsys, form, where):
    f = {"user": box.user, "managed": box.managed, "project": box.project / ".claude" / "settings.json",
         "local": box.project / ".claude" / "settings.local.json"}[where]
    f.write_text(_hook_settings(form))
    rc, line, _ = _setup(capsys)
    assert rc == 0 and line["hooks"].startswith(f"skipped: hooks already registered in {f}") and box.calls(False) == []


def test_exec_form_and_the_repository_root_are_seen(box, capsys, monkeypatch):
    f = box.project / ".claude" / "settings.json"
    f.write_text(_hook_settings("/opt/cogscribe", args=["hook", "-k", "5"]))
    (box.project / ".git").mkdir()
    (box.project / "src").mkdir()
    monkeypatch.chdir(box.project / "src")
    assert _setup(capsys)[1]["hooks"].startswith(f"skipped: hooks already registered in {f}")


@pytest.mark.parametrize("where", ["user", "project"])
def test_hooks_and_plugin_together_are_not_ready(box, capsys, where):
    f = box.user if where == "user" else box.project / ".claude" / "settings.json"
    f.write_text(_hook_settings("cogscribe hook"))
    local = box.project / ".claude" / "settings.local.json"
    on = {"enabledPlugins": {"cogscribe@cogscribe": True}}
    box.user.write_text(json.dumps({**(json.loads(box.user.read_text()) if box.user.exists() else {}), **on}))
    for flags in ([], ["--check"]):
        rc, line, _ = _setup(capsys, *flags)
        assert rc == 1 and line["hooks"].startswith("failed: ") and "twice" in line["hooks"] and str(f) in line["hooks"]
    local.write_text(json.dumps({"enabledPlugins": {"cogscribe@cogscribe": False}}))  # off in this project
    rc, line, _ = _setup(capsys)  # hooks in the user settings still run twice in every other project
    assert rc == (1 if where == "user" else 0) and "this project only" not in line["hooks"] and box.calls(False) == []


def test_hooks_of_one_project_only_say_so(box, capsys):
    f = box.project / ".claude" / "settings.json"
    f.write_text(_hook_settings("cogscribe hook"))
    rc, line, _ = _setup(capsys)
    assert rc == 0 and line["hooks"].startswith(f"skipped: hooks already registered in {f}")
    assert "this project only" in line["hooks"] and "every other project" in line["hooks"]
    box.user.write_text(_hook_settings("cogscribe hook"))
    assert "this project only" not in _setup(capsys)[1]["hooks"]


@pytest.mark.parametrize("other", ["cogscribe hooks", "my-cogscribe hook", "cogscribe pending add", "echo hook"])
def test_other_commands_do_not_count_as_registered(box, capsys, other):
    box.user.write_text(_hook_settings(other))
    assert _setup(capsys)[0] == 0
    assert "plugin install cogscribe@cogscribe" in box.calls()


def test_managed_hooks_only(box, capsys):
    box.managed.write_text(json.dumps({"allowManagedHooksOnly": True}))
    box.user.write_text(_hook_settings("cogscribe hook"))  # would not run: no excuse to report ready
    rc, line, _ = _setup(capsys)
    assert rc == 1 and line["hooks"].startswith("failed: ") and "administrator" in line["hooks"]
    box.managed.write_text(json.dumps({"allowManagedHooksOnly": True, **json.loads(_hook_settings("/x/cogscribe hook"))}))
    rc, line, _ = _setup(capsys)
    assert rc == 0 and line["hooks"].startswith(f"ok (managed hooks in {box.managed})")
    assert box.calls(False) == []


def test_managed_sources_order(box, capsys, monkeypatch):
    drop, plist = box.root / "managed" / "50-x.json", box.root / "managed" / "com.anthropic.claudecode.plist"
    box.managed.write_text(json.dumps({"allowManagedHooksOnly": True}))
    drop.write_text(json.dumps({"allowManagedHooksOnly": False}))  # a later drop-in replaces the value
    monkeypatch.setattr(setup, "_managed_files", lambda: [plist, box.managed, drop])
    assert _setup(capsys)[0] == 0
    plist.write_bytes(plistlib.dumps({"allowManagedHooksOnly": True}, fmt=plistlib.FMT_BINARY))
    rc, line, _ = _setup(capsys)
    assert rc == 1 and str(plist) in line["hooks"]


@pytest.mark.parametrize("which", ["managed", "user"])
def test_an_unreadable_settings_file_fails(box, capsys, which):
    f = getattr(box, which)
    f.write_text("{nope")
    rc, line, _ = _setup(capsys)
    assert rc == 1 and line["hooks"].startswith(f"failed: cannot read {f}") and box.calls(False) == []


def test_managed_drop_in_directory_is_read_in_name_order(tmp_path, monkeypatch):
    real = setup._managed_files()
    assert real[-1].name.endswith(".json") and all(p.is_absolute() for p in real)
    monkeypatch.setattr(setup.os, "listdir", lambda d: ["20-b.json", "notes.txt", "10-a.json"])
    assert [p.name for p in setup._managed_files()][-3:] == ["managed-settings.json", "10-a.json", "20-b.json"]


def test_disable_all_hooks_is_not_ready(box, capsys):
    box.user.write_text(json.dumps({"disableAllHooks": True}))
    rc, line, _ = _setup(capsys)
    assert rc == 1 and "disableAllHooks" in line["hooks"] and box.calls(False) == []


def test_managed_disable_all_hooks_stops_managed_hooks_too(box, capsys, monkeypatch):
    drop = box.root / "managed" / "50-x.json"
    monkeypatch.setattr(setup, "_managed_files", lambda: [box.managed, drop])
    own = {"allowManagedHooksOnly": True, **json.loads(_hook_settings("cogscribe hook"))}
    for base, later, where in (({**own, "disableAllHooks": True}, {}, box.managed), (own, {"disableAllHooks": True}, drop)):
        box.managed.write_text(json.dumps(base))
        drop.write_text(json.dumps(later))
        for flags in ([], ["--check"]):
            rc, line, _ = _setup(capsys, *flags)
            assert rc == 1 and line["hooks"].startswith("failed: ") and "disableAllHooks" in line["hooks"]
            assert str(where) in line["hooks"]
    box.managed.write_text(json.dumps({**own, "disableAllHooks": True}))
    drop.write_text(json.dumps({"disableAllHooks": False}))  # a later drop-in replaces the value
    assert _setup(capsys)[0] == 0 and box.calls(False) == []


@pytest.mark.parametrize("where", ["user", "managed"])
def test_missing_stop_and_guard_hooks_are_named(box, capsys, where):
    f = getattr(box, where)
    only = {"allowManagedHooksOnly": True} if where == "managed" else {}
    s = json.loads(_hook_settings("/x/cogscribe hook"))
    f.write_text(json.dumps({**only, **s}))
    rc, line, _ = _setup(capsys)
    assert rc == 0 and "cogscribe pending add" in line["hooks"] and "cogscribe check-note" in line["hooks"]
    s["hooks"]["Stop"] = [{"hooks": [{"type": "command", "command": "'/x/cogscribe' pending add --dir /m"}]}]
    f.write_text(json.dumps({**only, **s}))
    line = _setup(capsys)[1]
    assert "pending add" not in line["hooks"] and "cogscribe check-note" in line["hooks"]
    s["hooks"]["PreToolUse"] = [{"matcher": "Write", "hooks": [{"type": "command", "command": "cogscribe check-note"}]}]
    f.write_text(json.dumps({**only, **s}))
    assert _setup(capsys)[1]["hooks"] == (f"ok (managed hooks in {f})" if only else
                                          f"skipped: hooks already registered in {f}")


def test_stop_and_guard_hooks_of_one_project_only_are_named(box, capsys):
    hooks = {"pending add": "Stop", "check-note": "PreToolUse"}
    local = box.project / ".claude" / "settings.local.json"
    box.user.write_text(_hook_settings("cogscribe hook"))
    for here, event in hooks.items():
        local.write_text(_hook_settings(f"cogscribe {here}", event))
        rc, line, _ = _setup(capsys)
        (other,) = set(hooks) - {here}
        assert rc == 0 and f"`cogscribe {here}` (in this project only; elsewhere " in line["hooks"]
        assert f"`cogscribe {other}` ({hooks[other]}: " in line["hooks"]
    s = {"hooks": {e: json.loads(_hook_settings(f"cogscribe {c}", e))["hooks"][e] for c, e in hooks.items()}}
    box.user.write_text(json.dumps({"hooks": {**json.loads(_hook_settings("cogscribe hook"))["hooks"], **s["hooks"]}}))
    assert _setup(capsys)[1]["hooks"] == f"skipped: hooks already registered in {box.user}"


def test_no_claude_names_the_two_lines_to_type(box, capsys):
    (box.root / "bin" / "claude").unlink()
    rc, line, _ = _setup(capsys)
    assert rc == 1
    assert "/plugin marketplace add greenclaw/cogscribe" in line["hooks"] and "/plugin install cogscribe@cogscribe" in line["hooks"]


def test_a_failing_claude_command_is_one_line(box, capsys):
    box.claude(fail=True)
    rc, line, _ = _setup(capsys)
    assert rc == 1
    assert line["hooks"] == "failed: `claude plugin marketplace add greenclaw/cogscribe` exited 1: network unreachable"
    assert line["self-test"].startswith("ok")  # the later steps still run


def test_check_changes_nothing(box, capsys, monkeypatch):
    monkeypatch.setattr(embed, "model_available", lambda: False)
    rc, line, out = _setup(capsys, "--check")
    assert rc == 1 and "run: cogscribe setup" in line["model"] and "run: cogscribe setup" in line["hooks"]
    assert line["self-test"] == "skipped: needs the model" and "is ready" not in out
    assert box.calls() == []


def test_model_download_and_its_failure(box, capsys, monkeypatch):
    have = []
    monkeypatch.setattr(embed, "model_available", lambda: bool(have))
    monkeypatch.setattr(embed, "_resolve", lambda: ("m", "t"))
    monkeypatch.setattr(embed, "download", have.append)
    rc, line, out = _setup(capsys, "--no-plugin")
    assert rc == 0 and have == [embed.INT8]
    assert "downloading Xenova/bge-m3 (0.6 GB) to " in out and "\nmodel: ok (int8, Xenova/bge-m3)\n" in out
    have.clear()

    def boom(m):
        raise OSError("No space left on device")

    monkeypatch.setattr(embed, "download", boom)
    rc, line, _ = _setup(capsys, "--no-plugin")
    assert rc == 1 and line["model"].startswith("failed: OSError: No space left on device; check")


def test_no_plugin_never_touches_claude_or_path(box, capsys):
    rc, line, out = _setup(capsys, "--no-plugin")
    assert rc == 0 and set(line) == {"model", "self-test"} and box.calls(False) == []


def test_cogscribe_off_path_fails_with_the_fix(box, capsys):
    (box.root / "bin" / "cogscribe").rename(box.root / "cogscribe")
    rc, line, _ = _setup(capsys)
    assert rc == 1 and "uv tool update-shell" in line["path"]


@pytest.mark.parametrize("body", ["cat >/dev/null", "cat >/dev/null; echo 'cogscribe: semantic recall is OFF - X: y'", "exit 3"])
def test_self_test_failure(box, capsys, body):
    box.cogscribe(body)
    rc, line, _ = _setup(capsys)
    assert rc == 1 and line["self-test"].startswith("failed: ")


def test_self_test_removes_its_store_and_ignores_the_kill_switch(box, capsys, monkeypatch):
    monkeypatch.setenv("COGSCRIBE_DISABLE", "1")
    box.cogscribe('cat >/dev/null; echo "$3" > %s; [ "$COGSCRIBE_HOOK_BUDGET_S" -ge 60 ] && '  # slow is not "not ready"
               'echo "$COGSCRIBE_DISABLE - [project] setup-probe-harbor — x"' % (box.root / "dir"))
    assert _setup(capsys)[0] == 0
    assert not Path((box.root / "dir").read_text().strip()).exists()


def test_auto_memory_directory_note(box, capsys):
    box.user.write_text(json.dumps({"autoMemoryDirectory": "~/notes"}))
    rc, line, _ = _setup(capsys)
    assert rc == 0 and "~/notes" in line["note"] and "does not read" in line["note"]


def test_interrupt_is_clean(box, capsys, monkeypatch):
    def stop(**k):
        raise KeyboardInterrupt

    monkeypatch.setattr(setup, "run", stop)
    assert main(["setup"]) == 130


@pytest.mark.skipif(not embed.model_available(), reason="bge-m3 not in local HF cache")
def test_the_real_hook_passes_the_self_test():
    r = subprocess.run([sys.executable, "-m", "cogscribe.cli", "setup", "--no-plugin"], capture_output=True, text=True)
    assert r.returncode == 0 and "self-test: ok (" in r.stdout, r.stdout + r.stderr
