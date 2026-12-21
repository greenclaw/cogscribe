"""The Claude Code plugin (src/cogscribe as the plugin root): manifests, hook registrations and the wrapper's exit codes."""
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
PLUGIN = ROOT / "src" / "cogscribe"
RUN = PLUGIN / "hooks" / "run.sh"


def _json(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_marketplace_points_at_the_plugin_and_nothing_pins_a_version():
    market, plugin = _json(ROOT / ".claude-plugin" / "marketplace.json"), _json(PLUGIN / ".claude-plugin" / "plugin.json")
    (entry,) = market["plugins"]
    assert market["name"] == entry["name"] == plugin["name"] == "cogscribe"
    assert (ROOT / entry["source"]).resolve() == PLUGIN.resolve()
    # a version would keep every user on the copy of their install day
    assert "version" not in plugin and "version" not in entry and "version" not in market


def test_hooks_run_the_wrapper_with_the_documented_registrations():
    hooks = _json(PLUGIN / "hooks" / "hooks.json")["hooks"]
    got = {(event, g.get("matcher"), h.get("if"), h["command"])
           for event, groups in hooks.items() for g in groups for h in g["hooks"]}
    sh = 'sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" '
    assert got == {("UserPromptSubmit", None, None, sh + "hook"), ("Stop", None, None, sh + "pending add"),
                   ("PreToolUse", "Write", "Write(**/memory/**)", sh + "check-note"),
                   ("PreToolUse", "Edit", "Edit(**/memory/**)", sh + "check-note")}


def test_one_copy_of_the_skill():
    assert (PLUGIN / "skills" / "cogscribe-curate" / "SKILL.md").is_file()
    assert (ROOT / ".claude" / "skills" / "cogscribe-curate" / "SKILL.md").resolve() == (
        PLUGIN / "skills" / "cogscribe-curate" / "SKILL.md").resolve()


@pytest.fixture
def call(tmp_path):
    """Run the wrapper as a hook does: `binary` is a script body, installed where `where` says (None: nowhere)."""
    home, path = tmp_path / "home", tmp_path / "bin"
    (home / ".local" / "bin").mkdir(parents=True)
    path.mkdir()

    def _call(args, body=None, where="path", env=None, stdin="{}"):
        if body is not None:
            f = (path if where == "path" else home / ".local" / "bin") / "cogscribe"
            f.write_text("#!/bin/sh\n" + body + "\n")
            f.chmod(0o755)
        r = subprocess.run(["/bin/sh", str(RUN), *args], input=stdin, capture_output=True, text=True,
                           env={"HOME": str(home), "PATH": f"{path}:/usr/bin:/bin", **(env or {})})
        return r.returncode, r.stdout, r.stderr

    return _call


HOOKS = [["hook"], ["pending", "add"], ["check-note"]]


def test_no_binary_blocks_nothing_and_only_the_prompt_says_so(call):
    assert call(["hook"]) == (0, "cogscribe: not installed - run: uv tool install git+https://github.com/greenclaw/cogscribe "
                                 "&& cogscribe setup\n", "")
    assert call(["pending", "add"]) == (0, "", "")
    assert call(["check-note"]) == (0, "", "")


@pytest.mark.parametrize("where", ["path", "home"])
@pytest.mark.parametrize("args", HOOKS, ids="-".join)
def test_binary_gets_the_arguments_and_stdin(call, where, args):
    rc, out, _ = call(args, 'echo "args=$*"; cat', where, stdin='{"prompt": "x"}')
    assert rc == 0 and out == f"args={' '.join(args)}\n" + '{"prompt": "x"}'


@pytest.mark.parametrize("args", [["hook"], ["pending", "add"]], ids="-".join)
@pytest.mark.parametrize("code", [1, 2, 127])
def test_a_failing_binary_never_blocks_a_prompt_or_a_stop(call, args, code):
    rc, out, _ = call(args, f"echo usage >&2; exit {code}")
    assert rc == 0 and out == f"cogscribe: {' '.join(args)} failed (exit {code})\n"


def test_check_note_exit_code_and_reason_pass_through(call):
    assert call(["check-note"], "echo bad note >&2; exit 2") == (2, "", "bad note\n")


def test_an_cogscribe_older_than_check_note_refuses_no_write(call):
    rc, out, err = call(["check-note"], "echo \"usage: cogscribe [-h] {index,recall} ...\" >&2; "
                                        "echo \"cogscribe: error: argument cmd: invalid choice: 'check-note'\" >&2; exit 2")
    assert rc == 0 and out == "" and "not checked" in err and "uv tool upgrade cogscribe" in err
    said = "cogscribe: bad note: invalid choice: 'check-note'"  # a refusal quoting those words is still a refusal
    assert call(["check-note"], f'echo "{said}" >&2; exit 2') == (2, "", said + "\n")


@pytest.mark.parametrize("args", HOOKS, ids="-".join)
def test_kill_switch_silences_a_broken_or_missing_install(call, args):
    assert call(args, env={"COGSCRIBE_DISABLE": "1"}) == (0, "", "")
    assert call(args, "exit 2", env={"COGSCRIBE_DISABLE": "1"}) == (0, "", "")
    assert call(args, "exit 0", env={"COGSCRIBE_DISABLE": "0"})[0] == 0


def test_dangling_install_counts_as_missing(call, tmp_path):
    os.symlink(tmp_path / "gone", tmp_path / "bin" / "cogscribe")  # uv removed the tool's venv, the link stayed
    assert call(["hook"])[1].startswith("cogscribe: not installed")
