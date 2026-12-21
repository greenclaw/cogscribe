"""`cogscribe setup`: make this machine ready - the model, the Claude Code hooks (the plugin), PATH and a self-test.

Idempotent; one printed line per step (ok / skipped: why / failed: why and what to do); exit 0 only when cogscribe is
ready. The only command that downloads the model (embed.download). It never edits a settings file itself: the hooks come
from the plugin, which `claude plugin` installs.
"""
from __future__ import annotations

import getpass
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cogscribe import embed
from cogscribe.state import OLD_SWITCHES

REPO = "greenclaw/cogscribe"
MARKETPLACE = "cogscribe"
PLUGIN = f"cogscribe@{MARKETPLACE}"
OLD_PLUGIN = "engram@engram"  # before the rename; also the id of another vendor's plugin
CLAUDE_TIMEOUT_S = 300  # one `claude plugin` call; its own git clone gives up after 120 s
SELFTEST_TIMEOUT_S = 120  # a cold load of the model from a slow disk; also the hook's own time budget in the self-test
# the word before our subcommand in a hook entry, as a shell reads it: bare, a path, quoted in whole or in part
# ("$HOME"/bin/cogscribe hook), after `uv run --project <path>` or inside sh -c "..."
_WORD = r"""(?:^|(?<=[\s"']))((?:"[^"]*"|'[^']*'|[^\s"'])+)\s+"""
HOOK_CALLS = {c: re.compile(_WORD + c.replace(" ", r"\s+") + r"""(?=$|[\s;&|"'])""")
              for c in ("hook", "pending add", "check-note")}


class StepFailed(Exception):
    """The step's `failed:` text: why, and what to do."""


def _managed_files() -> list[Path]:
    """Claude Code's managed settings sources on this OS, each group in merge order (a later file wins)."""
    if sys.platform == "darwin":
        prefs = Path("/Library/Managed Preferences")
        plists = [prefs / "com.anthropic.claudecode.plist", prefs / getpass.getuser() / "com.anthropic.claudecode.plist"]
        base = Path("/Library/Application Support/ClaudeCode")
    else:
        plists, base = [], Path("/etc/claude-code")
    drop = base / "managed-settings.d"
    try:
        names = sorted(n for n in os.listdir(drop) if n.endswith(".json"))
    except (FileNotFoundError, NotADirectoryError):
        names = []
    except OSError as e:
        raise StepFailed(_unreadable(drop, e)) from e
    return [*plists, base / "managed-settings.json", *(drop / n for n in names)]


def _unreadable(path: Path, e: BaseException) -> str:
    return (f"cannot read {path} ({_one_line(e)}), so it is unknown which hooks may run; repair the file "
            "(a managed one: ask an administrator), then run cogscribe setup again")


def _read(files) -> list[tuple[Path, dict]]:
    """(path, settings) of each file that exists; one that cannot be read or parsed fails the step."""
    out = []
    for p in files:
        try:
            data = p.read_bytes()
            s = plistlib.loads(data) if p.suffix == ".plist" else json.loads(data)
            if not isinstance(s, dict):
                raise ValueError("not a JSON object")
        except (FileNotFoundError, NotADirectoryError):
            continue
        except Exception as e:
            raise StepFailed(_unreadable(p, e)) from e
        out.append((p, s))
    return out


def _user_files() -> list[Path]:
    """The user settings, then the current project's (the directory's and, inside a repository, its root's)."""
    cwd = Path.cwd()
    root = next((d for d in (cwd, *cwd.parents) if (d / ".git").exists()), cwd)
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    files = [config / "settings.json"]
    files += [d / ".claude" / n for d in (root, cwd) for n in ("settings.json", "settings.local.json")]
    return list(dict.fromkeys(files))


def _whose(word: str, before: str) -> str | None:
    """Whose command a hook starts by this word, `before` being the entry's text up to it: "cogscribe"; "engram", the old
    name as our link (scripts/reinstall.sh); "old", this tool from before the rename; "gone", an engram that is not there;
    "unknown", a path that cannot be resolved here; None, another tool called engram."""
    if Path(word).name == "cogscribe":
        return "cogscribe"
    if "/" not in word and re.search(r"\buv\s+run\b[^;&|]*$", before):
        return "old"  # a checkout's command, whatever PATH holds; the other tool of that name is no Python project
    p = Path(os.path.expandvars(word)).expanduser()
    if not p.is_absolute():
        if "/" in word:
            return "unknown"
        p = Path(shutil.which("engram") or Path.home() / ".local" / "bin" / "engram")
    if not p.exists():  # what a shell would still expand names no file here
        return "unknown" if re.search(r"[$`()\\*?\[{]", str(p)) else "gone"
    p = p.resolve()
    if p.name == "cogscribe":
        return "engram"
    with p.open("rb") as f:  # the script uv and pip write for a tool's command
        return "old" if b"from engram.cli import main" in f.read(1000) else None


def _entries(settings: dict, command: str):
    """(word, the entry's text before it) of every hook entry that calls `<command>` of a cogscribe or an engram."""
    hooks = settings.get("hooks")
    for groups in hooks.values() if isinstance(hooks, dict) else ():
        for g in groups if isinstance(groups, list) else ():
            for h in (g.get("hooks") if isinstance(g, dict) else None) or ():
                if isinstance(h, dict):
                    args = h.get("args") if isinstance(h.get("args"), list) else []
                    text = " ".join(map(str, [h.get("command") or "", *args]))
                    for m in HOOK_CALLS[command].finditer(text):
                        word = re.sub(r""""[^"]*"|'[^']*'""", lambda q: q[0][1:-1], m[1])
                        if word.rpartition("/")[2] in ("cogscribe", "engram"):
                            yield word, text[:m.start()]


def _calls(settings: dict, command: str = "hook") -> set[str]:
    """How the hook entries of these settings call `cogscribe <command>` (_whose); empty: they do not."""
    return {_whose(*e) for e in _entries(settings, command)} - {None, "unknown"}


def _note_unresolved(sources) -> None:
    """Name the hooks whose engram cannot be judged from here; they do not count as registered."""
    for p, s in sources:
        for word in sorted({e[0] for c in HOOK_CALLS for e in _entries(s, c) if _whose(*e) == "unknown"}):
            print(f"note: {p} calls {word}, which cannot be checked from here; if it is this tool's old name, every recall "
                  "and commit may run twice: write cogscribe there instead")


def _old_name(sources) -> str:
    """The end of the step's line when hooks call us by the old name ('' when none do). Fails the step where that makes
    everything run twice (the version from before the rename still there, or a command registered under both names) and
    where a hook's engram is not there."""
    calls = {c: {name: p for p, s in sources for name in _calls(s, c)} for c in HOOK_CALLS}
    for c, by in calls.items():
        if "old" in by:
            raise StepFailed(f"{by['old']} still runs this tool's old version, engram; write cogscribe instead of engram "
                             "there, run: uv tool uninstall engram (where uv installed it), then run cogscribe setup again")
        if "gone" in by:
            raise StepFailed(f"{by['gone']} calls engram, which is not installed, so that hook fails every time; write "
                             "cogscribe instead of engram there (this tool's old name), or remove the hook if it was "
                             "another tool's, then run cogscribe setup again")
        if len(by) > 1:
            raise StepFailed(f"`{c}` is registered twice, as cogscribe in {by['cogscribe']} and by its old name engram "
                             f"in {by['engram']}, so it runs twice; remove the engram hooks")
    if old := next((by["engram"] for by in calls.values() if "engram" in by), None):
        return f" - old name engram in {old}, works through the link; replace it by cogscribe"
    return ""


def _old_plugin(sources) -> None:
    """Fail the step while our plugin from before the rename is on: its hooks and the new ones would both run. Another
    vendor's plugin has the same id, so only its marketplace's owner tells; when that cannot be read, a note says so."""
    if not _plugin_on(sources, OLD_PLUGIN):
        return
    what = "the plugin marketplace engram"
    try:
        where = next(m["installLocation"] for m in json.loads(_claude("marketplace", "list", "--json"))
                     if m.get("name") == "engram")
        what = Path(where) / ".claude-plugin" / "marketplace.json"
        owner = json.loads(what.read_bytes())["owner"]["name"]
    except (StepFailed, StopIteration, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        print(f"note: the plugin {OLD_PLUGIN} is on, and whose it is could not be read from {what} ({_one_line(e)}); "
              "if it is greenclaw's, this tool under its old name, every recall and commit runs twice")
        return
    if owner == "greenclaw":
        raise StepFailed(f"the plugin {OLD_PLUGIN}, this tool under its old name, is on too, so every recall and commit "
                         f"would run twice; run: claude plugin uninstall {OLD_PLUGIN}  and  claude plugin marketplace "
                         "remove engram  then cogscribe setup again")

def _missing(sources, here=()) -> str:
    """What hand-registered hooks leave out, as the end of the step's line ('' when nothing). `here`: this project's
    settings, when `sources` are those every project sees; a hook found only there is named as such."""
    does = {"pending add": "Stop: no queue, journal or background curation",
            "check-note": "PreToolUse: no check of written notes"}
    def found(where, c):
        return any(_calls(s, c) for _, s in where)

    out = [f"`cogscribe {c}` ({'in this project only; elsewhere ' if found(here, c) else ''}{why})"
           for c, why in does.items() if not found(sources, c)]
    return f" - not registered: {', '.join(out)}; see README, Manual setup" if out else ""


def _managed_on(managed, key: str) -> Path | None:
    """The managed file that turns `key` on, or None. A plist's true counts by itself; among the JSON files the last one
    that sets the key decides."""
    by = None
    for p, s in managed:
        v = s.get(key)
        if p.suffix == ".plist" and v is True:
            return p
        if v is not None and p.suffix != ".plist":
            by = p if v is True else None
    return by


def _plugin_on(sources, plugin: str = PLUGIN) -> bool:
    """Whether enabledPlugins turns the plugin on, in these settings (a later source wins)."""
    on = False
    for _, s in sources:
        plugins = s.get("enabledPlugins")
        if isinstance(plugins, dict) and plugin in plugins:
            on = bool(plugins[plugin])
    return on


def _claude(*args: str) -> str:
    """stdout of `claude plugin <args>`."""
    exe = shutil.which("claude")
    if exe is None:
        raise StepFailed("no claude command on PATH; type these two lines in a Claude Code session instead: "
                         f"/plugin marketplace add {REPO}  and  /plugin install {PLUGIN}")
    r = subprocess.run([exe, "plugin", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       timeout=CLAUDE_TIMEOUT_S)
    if r.returncode:
        why = " ".join((r.stderr.strip() or r.stdout.strip()).split())[-300:]
        raise StepFailed(f"`claude plugin {' '.join(args)}` exited {r.returncode}: {why}")
    return r.stdout


def _installed() -> dict | None:
    """The plugin's user-scope install as `claude plugin list` shows it."""
    return next((p for p in json.loads(_claude("list", "--json"))
                 if p.get("id") == PLUGIN and p.get("scope") == "user"), None)


def _model(check: bool) -> str:
    m = embed.active()
    if embed.model_available():
        return f"ok ({m.name}, {m.repo})"
    from huggingface_hub.constants import HF_HUB_CACHE

    if check:
        raise StepFailed(f"{m.repo} is not in {HF_HUB_CACHE}; run: cogscribe setup (downloads {m.size})")
    print(f"model: downloading {m.repo} ({m.size}) to {HF_HUB_CACHE}", flush=True)
    try:
        embed.download(m)
        embed._resolve()
    except Exception as e:
        raise StepFailed(f"{_one_line(e)}; check the network and the free disk space ({m.size}), then run "
                         "cogscribe setup again, which continues the download") from e
    return f"ok ({m.name}, {m.repo})"


def _hooks(check: bool) -> str:
    managed = _read(_managed_files())
    if off := _managed_on(managed, "disableAllHooks"):  # managed hooks included
        raise StepFailed(f"{off} turns every hook off (disableAllHooks); an administrator must remove that line")
    calling = [p for p, s in managed if _calls(s)]
    if only := _managed_on(managed, "allowManagedHooksOnly"):  # no plugin: its hooks would not run
        _note_unresolved(managed)
        if calling:
            return f"ok (managed hooks in {calling[0]})" + _old_name(managed) + _missing(managed)
        raise StepFailed(f"{only} allows only managed hooks (allowManagedHooksOnly), so the plugin's hooks would not "
                         "run; an administrator must register Cogscribe there (README, Manual setup)")
    own = _read(_user_files())
    for p, s in own:
        if s.get("disableAllHooks") is True:
            raise StepFailed(f"{p} turns every hook off (disableAllHooks); remove that line, then run cogscribe setup again")
    _note_unresolved([*own, *managed])
    _old_plugin([*own, *managed])
    old = _old_name([*own, *managed])
    calling += [p for p, s in own if _calls(s)]
    if calling:  # a second registration would double every recall and commit
        wide = [*((p, s) for p, s in own if p == _user_files()[0]), *managed]  # what every project sees
        wide_calls, wide_on = any(_calls(s) for _, s in wide), _plugin_on(wide)
        if _plugin_on([*own, *managed]) or (wide_calls and wide_on):
            raise StepFailed(f"{calling[0]} registers Cogscribe's hooks and the plugin {PLUGIN} is on too, so every recall "
                             "and commit runs twice; keep one: remove the Cogscribe hooks from that file, or run: "
                             f"claude plugin uninstall {PLUGIN}")
        line = f"skipped: hooks already registered in {calling[0]}" + old
        line += _missing(wide, own) if wide_calls else _missing([*managed, *own])
        if not wide_calls and not wide_on:
            line += (" - this project only, every other project has no Cogscribe hooks; to cover them all, remove the "
                     "Cogscribe hooks from that file and run cogscribe setup again")
        return line
    have = _installed()
    ready = bool(have and have.get("enabled"))
    if check:
        if ready:
            return f"ok (plugin {PLUGIN})"
        raise StepFailed(f"the plugin {PLUGIN} is {'disabled' if have else 'not installed'}; run: cogscribe setup")
    if any(m.get("name") == MARKETPLACE for m in json.loads(_claude("marketplace", "list", "--json"))):
        _claude("marketplace", "update", MARKETPLACE)
    else:
        _claude("marketplace", "add", REPO)
    _claude("update" if ready else "install", PLUGIN)  # install also turns a disabled plugin on
    if not ((have := _installed()) and have.get("enabled")):
        raise StepFailed(f"claude reported success, but `claude plugin list` shows no enabled {PLUGIN}")
    return f"ok (plugin {PLUGIN})"


def _path(check: bool) -> str:
    if shutil.which("cogscribe") is None:
        raise StepFailed("the command cogscribe is not on PATH, and the curator skill calls it; run: uv tool update-shell, "
                         "then open a new terminal and run cogscribe setup again")
    return "ok"


def _binary() -> str:
    """The cogscribe a hook would run (hooks/run.sh: PATH, else ~/.local/bin), else the one running this."""
    local = Path.home() / ".local" / "bin" / "cogscribe"
    return shutil.which("cogscribe") or str(local if local.exists() else Path(sys.executable).with_name("cogscribe"))


def _selftest(check: bool) -> str:
    if not embed.model_available():
        return "skipped: needs the model"
    with tempfile.TemporaryDirectory(prefix="cogscribe-setup-") as tmp:
        for name, about in (("setup-probe-harbor", "The ferry to the island leaves from the north harbor at seven"),
                            ("setup-probe-bread", "Bread dough needs a second rise before it goes into the oven")):
            (Path(tmp) / f"{name}.md").write_text(
                f"---\nname: {name}\ndescription: {about}\ntype: project\n---\n{about}.\n", encoding="utf-8")
        t0 = time.monotonic()
        r = subprocess.run([_binary(), "hook", "--dir", tmp, "-k", "1"], capture_output=True, text=True,
                           input=json.dumps({"prompt": "When does the boat to the island depart?"}),
                           env={**os.environ, "COGSCRIBE_DISABLE": "0", "ENGRAM_DISABLE": "0",
                                "COGSCRIBE_HOOK_BUDGET_S": str(SELFTEST_TIMEOUT_S)},
                           timeout=SELFTEST_TIMEOUT_S)
        took = time.monotonic() - t0
    if r.returncode or "] setup-probe-harbor " not in r.stdout:
        why = " ".join((r.stdout + r.stderr).split())[-300:] or "no output"
        raise StepFailed(f"`{_binary()} hook` did not recall the test note (exit {r.returncode}): {why}")
    return f"ok (the hook recalled a test note in {took:.1f} s)"


def _auto_memory_note() -> str | None:
    """cogscribe does not read a custom autoMemoryDirectory: say so when one is set."""
    try:
        sources = _read([*_managed_files(), *_user_files()])
    except StepFailed:  # the hooks step reports it
        return None
    for p, s in sources:
        if d := s.get("autoMemoryDirectory"):
            return (f"note: {p} sets autoMemoryDirectory to {d}; Cogscribe does not read that directory yet, only "
                    "~/.claude/projects/<project>/memory")
    return None


def _old_variables() -> list[str]:
    """A line for each ENGRAM_* variable, set here or by a settings file's env, that nothing reads any more, and for each
    settings file that cannot be read (the hooks step need not have read them all)."""
    names, bad = set(os.environ), []
    for files in (_managed_files, _user_files):
        try:
            paths = files()
        except StepFailed as e:
            bad.append(e)
            continue
        for p in paths:
            try:
                for _, s in _read([p]):
                    names |= set(s["env"]) if isinstance(s.get("env"), dict) else set()
            except StepFailed as e:
                bad.append(e)
    return [*(f"note: variables that the settings set are not all checked: {e}" for e in bad),
            *(f"note: {n} is set and no longer read; its name is now COGSCRIBE_{n.removeprefix('ENGRAM_')}"
              for n in sorted(names) if n.startswith("ENGRAM_") and n not in OLD_SWITCHES)]


NEXT = f"""
Cogscribe is ready. Start a new Claude Code session: the hooks load when a session starts.
Your notes are markdown files in ~/.claude/projects/<project>/memory.
After a session has been idle for a while, a headless Claude run curates its learnings into notes in the background. It
uses your Claude plan, at most once an hour per project.
COGSCRIBE_AUTO=0 stops only those runs, COGSCRIBE_DISABLE=1 stops everything Cogscribe does in a session.
Update: uv tool upgrade cogscribe && cogscribe setup
Uninstall: claude plugin uninstall {PLUGIN}; claude plugin marketplace remove {MARKETPLACE}; uv tool uninstall cogscribe
(your notes stay; the model stays in the Hugging Face cache)"""


def _one_line(e: BaseException) -> str:
    return f"{type(e).__name__}: {' '.join(str(e).split())[:300]}"


def run(check: bool = False, plugin: bool = True) -> int:
    steps = [("model", _model), *([("hooks", _hooks), ("path", _path)] if plugin else []), ("self-test", _selftest)]
    ready = True
    for name, step in steps:
        try:
            line = step(check)
        except StepFailed as e:
            ready, line = False, f"failed: {e}"
        except Exception as e:  # noqa: BLE001 - one broken step must not hide the others' lines
            ready, line = False, f"failed: {_one_line(e)}"
        print(f"{name}: {line}", flush=True)
    if plugin and (note := _auto_memory_note()):
        print(note)
    for line in _old_variables():
        print(line)
    if not ready:
        print("Cogscribe is not ready: fix the failed steps above, then run cogscribe setup again")
        return 1
    if plugin and not check:
        print(NEXT)
    return 0
