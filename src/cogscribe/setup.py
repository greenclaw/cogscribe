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

REPO = "greenclaw/cogscribe"
MARKETPLACE = "cogscribe"
PLUGIN = f"cogscribe@{MARKETPLACE}"
CLAUDE_TIMEOUT_S = 300  # one `claude plugin` call; its own git clone gives up after 120 s
SELFTEST_TIMEOUT_S = 120  # a cold load of the model from a slow disk; also the hook's own time budget in the self-test
# a cogscribe command in a hook entry: bare, an absolute or ~ path (quoted or not), `uv run --project <path> cogscribe hook ...`
HOOK_CALLS = {c: re.compile(r"""(?:^|[\s/"'])cogscribe["']?\s+""" + c.replace(" ", r"\s+") + r"""(?=$|[\s;&|"'])""")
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


def _calls_cogscribe(settings: dict, command: str = "hook") -> bool:
    """True when a hook entry of these settings runs `cogscribe <command>`."""
    hooks = settings.get("hooks")
    for groups in hooks.values() if isinstance(hooks, dict) else ():
        for g in groups if isinstance(groups, list) else ():
            for h in (g.get("hooks") if isinstance(g, dict) else None) or ():
                if isinstance(h, dict):
                    args = h.get("args") if isinstance(h.get("args"), list) else []
                    if HOOK_CALLS[command].search(" ".join(map(str, [h.get("command") or "", *args]))):
                        return True
    return False


def _missing(sources, here=()) -> str:
    """What hand-registered hooks leave out, as the end of the step's line ('' when nothing). `here`: this project's
    settings, when `sources` are those every project sees; a hook found only there is named as such."""
    does = {"pending add": "Stop: no queue, journal or background curation",
            "check-note": "PreToolUse: no check of written notes"}
    def found(where, c):
        return any(_calls_cogscribe(s, c) for _, s in where)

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


def _plugin_on(sources) -> bool:
    """Whether enabledPlugins turns the plugin on, in these settings (a later source wins)."""
    on = False
    for _, s in sources:
        plugins = s.get("enabledPlugins")
        if isinstance(plugins, dict) and PLUGIN in plugins:
            on = bool(plugins[PLUGIN])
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
    calling = [p for p, s in managed if _calls_cogscribe(s)]
    if only := _managed_on(managed, "allowManagedHooksOnly"):  # no plugin: its hooks would not run
        if calling:
            return f"ok (managed hooks in {calling[0]})" + _missing(managed)
        raise StepFailed(f"{only} allows only managed hooks (allowManagedHooksOnly), so the plugin's hooks would not "
                         "run; an administrator must register Cogscribe there (README, Manual setup)")
    own = _read(_user_files())
    for p, s in own:
        if s.get("disableAllHooks") is True:
            raise StepFailed(f"{p} turns every hook off (disableAllHooks); remove that line, then run cogscribe setup again")
    calling += [p for p, s in own if _calls_cogscribe(s)]
    if calling:  # a second registration would double every recall and commit
        wide = [*((p, s) for p, s in own if p == _user_files()[0]), *managed]  # what every project sees
        wide_calls, wide_on = any(_calls_cogscribe(s) for _, s in wide), _plugin_on(wide)
        if _plugin_on([*own, *managed]) or (wide_calls and wide_on):
            raise StepFailed(f"{calling[0]} registers Cogscribe's hooks and the plugin {PLUGIN} is on too, so every recall "
                             "and commit runs twice; keep one: remove the Cogscribe hooks from that file, or run: "
                             f"claude plugin uninstall {PLUGIN}")
        line = f"skipped: hooks already registered in {calling[0]}" 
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
                           env={**os.environ, "COGSCRIBE_DISABLE": "0", "COGSCRIBE_HOOK_BUDGET_S": str(SELFTEST_TIMEOUT_S)},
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
    if not ready:
        print("Cogscribe is not ready: fix the failed steps above, then run cogscribe setup again")
        return 1
    if plugin and not check:
        print(NEXT)
    return 0
