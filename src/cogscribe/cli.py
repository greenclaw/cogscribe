"""cogscribe CLI: `cogscribe index --dir X` and `cogscribe recall "query" --dir X`."""
from __future__ import annotations

import argparse
import os
import re
from pathlib import Path


def _projects_dir() -> Path:
    """Claude Code's projects/ directory: under CLAUDE_CONFIG_DIR when set, else ~/.claude."""
    cfg = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(cfg) if cfg else Path.home() / ".claude") / "projects"


def _slug(path: str) -> str:
    """Claude Code's directory name for a project path (probed on 2.1.353): NFC, every UTF-16 unit outside
    [A-Za-z0-9] becomes '-'; over 200 units, the first 200 plus '-' and a base-36 hash of the path."""
    import unicodedata

    path = unicodedata.normalize("NFC", path)
    name = re.sub(r"[^A-Za-z0-9]", lambda m: "--" if m[0] > "\uffff" else "-", path)
    if len(name) <= 200:
        return name
    h, raw = 0, path.encode("utf-16-le", "surrogatepass")
    for i in range(0, len(raw), 2):
        h = (h * 31 + int.from_bytes(raw[i:i + 2], "little")) & 0xFFFFFFFF
    h = min(h, 2**32 - h)  # JS: Math.abs of the signed 32-bit value
    digits = ""
    while h:
        h, r = divmod(h, 36)
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + digits
    return f"{name[:200]}-{digits or '0'}"


def _main_root(start: str) -> str:
    """The main repository root of a directory, as Claude Code names a project's memory: all worktrees and
    subdirectories of one repository share it; a submodule or nested repository is its own root; outside a
    repository it is the directory itself. Reads git's files, starts no process (the hooks' hot path). The
    directory may be gone (a removed worktree): its parents still lead to the root."""
    start = os.path.realpath(start)
    d = start
    while True:
        git = os.path.join(d, ".git")
        if os.path.isdir(git):
            return d
        if os.path.isfile(git):
            return _worktree_main(d, git) or d
        if d == os.path.dirname(d):
            return start
        d = os.path.dirname(d)


def _worktree_main(d: str, git: str) -> str | None:
    """The main root behind a linked worktree's .git file; None for a submodule, --separate-git-dir or anything
    git itself did not link. Both directions are checked (the worktree is registered in the repository it names):
    an unpacked archive with a forged .git file must not read another project's memory."""
    def read(*p) -> str:
        with open(os.path.join(*p), encoding="utf-8", errors="surrogateescape") as f:
            return f.read().strip()

    try:
        gitdir = os.path.realpath(os.path.join(d, read(git).removeprefix("gitdir:").strip()))
        common = os.path.realpath(os.path.join(gitdir, read(gitdir, "commondir")))
        back = os.path.realpath(os.path.join(gitdir, read(gitdir, "gitdir")))
    except (OSError, ValueError):  # no commondir: not a linked worktree
        return None
    if os.path.dirname(gitdir) != os.path.join(common, "worktrees") or back != os.path.realpath(git):
        return None
    return os.path.dirname(common) if os.path.basename(common) == ".git" else common  # a bare repository: itself


def _store_candidates(start: str) -> list[Path]:
    """Where the memory store of a session started in `start` can be, best first: the main repository root's, then
    the raw directory's (cut at /.worktrees/), which cogscribe used before it read git's files."""
    projects, name = _projects_dir(), os.environ.get("CLAUDE_CODE_PROJECT_DIR_NAME", "")
    if os.environ.get("CLAUDE_CONFIG_DIR") and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        return [projects / name / "memory"]  # Claude Code ignores the name without CLAUDE_CONFIG_DIR
    return [projects / _slug(p) / "memory" for p in (_main_root(start), start.split("/.worktrees/")[0])]


def _is_session_store(mem_dir, start: str) -> bool:
    """Is this the store whose MEMORY.md Claude Code puts into a session started in `start`? Not another one given
    with --dir, nor the older lookup's."""
    try:
        return os.path.samefile(mem_dir, _store_candidates(start)[0])
    except OSError:  # Claude Code's own store does not exist
        return False


def default_memory_dir(start=None) -> Path | None:
    """The Claude Code auto-memory store of a session started in `start` (default: this process's
    CLAUDE_PROJECT_DIR or working directory), or None when none exists."""
    start = str(start) if start else _start_dir()
    return next((d for d in _store_candidates(start) if d.is_dir()), None) if start else None


def _start_dir(payload=None) -> str | None:
    """The directory the session started in: CLAUDE_PROJECT_DIR (Claude Code sets it for hooks and keeps it when
    Claude changes directory), else the hook JSON's cwd, else the working directory; None when that one is gone."""
    cwd = payload.get("cwd") if isinstance(payload, dict) else None
    if start := os.environ.get("CLAUDE_PROJECT_DIR") or (cwd if isinstance(cwd, str) else None):
        return start
    try:
        return os.getcwd()
    except OSError:
        return None


_STRAIGHT = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def _store_of(path: Path) -> Path | None:
    """The cogscribe store a note belongs to: a `memory` dir that holds a MEMORY.md index, or a Claude auto-memory
    store (<config dir>/projects/<slug>/memory) — guarded before its index exists. None otherwise."""
    for d in path.parents:
        if d.name == "memory":
            ok = (d / "MEMORY.md").exists() or d.parent.parent == _projects_dir()
            return d if ok else None
    return None


def _near_miss_links(path: Path, text: str, store: Path, before: str | None = None) -> list[tuple[str, str]]:
    """check-note's link rule: (target, stem) per [[link]] of the resulting note that resolves to no note but
    loosely matches exactly one live note, minus those the note already held (`before`, the text on disk): an
    unrelated edit of a note with an old near miss passes, fix-links clears those. Notes are read from disk,
    frontmatter only (the hot path); the note being written counts once, with its new text (compared resolved:
    a hook path with .. or a symlink must not add its old copy)."""
    from cogscribe.core import (
        INDEX_FILE,
        link_index,
        link_near_misses,
        note_header,
        read_header,
    )
    from cogscribe.state import DIRS

    me = path.resolve()
    notes = [(p, *read_header(p)) for p in store.rglob("*.md")
             if p.name != INDEX_FILE and DIRS.isdisjoint(p.relative_to(store).parts) and p.resolve() != me]
    idx = link_index([*notes, (path, *note_header(text, path))])
    found = link_near_misses(text, idx)
    old = {t for t, _ in link_near_misses(before.replace("\r\n", "\n"), idx)} if before else set()
    return [(t, s) for t, s in found if t not in old]


def _overdue(path: str) -> str:
    """' — overdue: …' for a list note's recall hit line; '' for other notes or on any failure."""
    try:
        from cogscribe.listnote import overdue_suffix

        return overdue_suffix(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — the hit line prints unchanged
        return ""


def _retired(path: str, meta) -> str:
    """' — mentions retired: …' when the note at path names an identifier a live note lists in `retires`
    (sweep's matching rule); '' otherwise or on any failure."""
    try:
        from cogscribe.sweep import matched_ids, scan_lines

        ids = {i for m in meta if m.get("retires") and not m.get("invalidated") and m.get("path") != path
               for i in m["retires"]}
        if not ids:
            return ""
        lines = scan_lines(Path(path).read_text(encoding="utf-8"))
        found = sorted({i for _, ln in lines for i in matched_ids(ln, ids)})
        return f" — mentions retired: {', '.join(' '.join(i.split()) for i in found)}" if found else ""
    except Exception as e:  # noqa: BLE001 — the hit line prints unchanged, the failure shows on stderr
        import sys

        print(f"cogscribe hook: retired: {' '.join(str(e).split())[:200]}", file=sys.stderr)
        return ""


def _recall_off(what: str, e: BaseException) -> str:
    """The one hook line naming why a recall part is off; message bounded to one line (note text is untrusted)."""
    return f"cogscribe: {what} recall is OFF - {type(e).__name__}: {' '.join(str(e).split())[:300]}"


def _journal_off(mem_dir) -> None:
    """Print the journal's OFF line for a store (nested in another repo, or its last commit failed). Never raises."""
    try:
        if Path(mem_dir).is_dir():
            from cogscribe.journal import off_reason

            if why := off_reason(mem_dir):
                print(f"cogscribe: journal is OFF - {why}")
    except Exception:  # noqa: BLE001 — an extra line, never the hook's failure
        pass


def _auto_off(mem_dir) -> None:
    """Print the auto-curation OFF line when the store's last automatic run (or its spawn) failed. Never raises."""
    try:
        from cogscribe.auto import ERROR_FILE
        from cogscribe.journal import read_error
        from cogscribe.state import state_dir

        if why := read_error(state_dir(mem_dir) / ERROR_FILE):
            print(f"cogscribe: auto-curation is OFF - {why}")
    except Exception:  # noqa: BLE001 — an extra line, never the hook's failure
        pass


def _index_error(mem_dir) -> str | None:
    """Why the last detached index build failed, or None: its recorded error, or its pid file left behind by a dead
    process (killed, or it never started properly). Read before recall: a build that completes removes both, and the
    failure must show once. The paths are store.ERROR_FILE and BUILD_FILE (not imported: numpy). Never raises."""
    try:
        from cogscribe.journal import read_error
        from cogscribe.state import state_dir

        d = state_dir(mem_dir)
        if why := read_error(d / "index-error"):
            return why
        pid = int((d / "index-build").read_text())
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            (d / "index-build").unlink(missing_ok=True)
            return f"the background build (pid {pid}) ended without finishing"
    except Exception:  # noqa: BLE001 — an extra line, never the hook's failure; usually neither file exists
        pass
    return None


def check_note() -> int:
    """PreToolUse hook on Write/Edit: refuse a memory note cogscribe can't read (exit 2, reason on stderr →
    Claude rewrites it). Never blocks on its own failure. Registered with an `if` path filter, so it
    only spawns for memory/ files."""
    import json
    import sys

    from cogscribe.state import switched_on

    if switched_on("DISABLE"):
        return 0
    try:
        data = json.load(sys.stdin)
        inp = data.get("tool_input") or {}
        path = Path(inp.get("file_path") or "")
        store = _store_of(path) if path.suffix == ".md" else None
        if store is None:
            return 0
        new = inp.get("new_string") or ""
        before = None  # the note on disk, for the list-flag rule
        if data.get("tool_name") == "Write":
            text = inp.get("content") or ""
            try:
                before = path.read_text(encoding="utf-8")
            except (OSError, ValueError):  # absent or unreadable: nothing to compare against
                pass
        elif data.get("tool_name") == "Edit":
            old = inp.get("old_string") or ""
            if not old:  # Edit with an empty old_string creates the file
                if path.exists():
                    return 0
                text = new
            else:
                text = before = path.read_text(encoding="utf-8")
                if old not in text:  # Claude Code's Edit also matches curly quotes as straight ones
                    text = text.translate(_STRAIGHT)
                    if old not in text:
                        return 0  # the Edit itself will fail; nothing to judge
                text = text.replace(old, new, -1 if inp.get("replace_all") else 1)
        else:
            return 0
        text = text.replace("\r\n", "\n")  # what read_text gives the indexer on disk
        from cogscribe import listnote
        from cogscribe.core import (
            INDEX_FILE,
            bare_ref_error,
            frontmatter_error,
            secret_error,
        )

        bare = None  # a NEW bare #N reference (one the text on disk did not hold)
        secret = secret_error(text, path)
        if secret or path.name == INDEX_FILE:  # the index: only the secret and bare-reference rules
            refused = secret or bare_ref_error(text, path, before)
            if refused:
                print(f"cogscribe: {refused}", file=sys.stderr)
            return 2 if refused else 0
        err = frontmatter_error(text, path)
        problems = [] if err else listnote.violations(text, before)
        links = [] if err or problems else _near_miss_links(path, text, store, before)
        bare = None if err or problems or links else bare_ref_error(text, path, before)
    except Exception as e:  # noqa: BLE001 — a guard bug must never block a write, but must show
        why = " ".join(f"{type(e).__name__}: {e}".split())
        print(f"cogscribe check-note: internal error, not checked: {why}", file=sys.stderr)
        return 0
    if err:
        print(f"cogscribe: memory note frontmatter is not valid — {err}", file=sys.stderr)
        return 2
    if problems:
        print(f"cogscribe: {path.name} is a list note (list: true) and breaks its rules:", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 2
    if links:
        for t, stem in links:
            print(f"cogscribe: {path.name}: [[{t}]] matches no note's file stem or name, but note {stem}.md is a near "
                  f"match; link it by its file stem: [[{stem}]] (an alias stays: [[{stem}|...]])", file=sys.stderr)
        return 2
    if bare:
        print(f"cogscribe: {bare}", file=sys.stderr)
        return 2
    return 0


def main(argv=None) -> int:
    import sys

    argv = sys.argv[1:] if argv is None else argv
    # ponytail: dispatched before the parser (hot path); only -h/--help reaches argparse, since an argparse
    # error (exit 2) would read as "refuse the write" to a registered hook.
    if argv[:1] == ["check-note"] and not {"-h", "--help"} & set(argv[1:]):
        return check_note()
    p = argparse.ArgumentParser(prog="cogscribe", description="Curated agent memory: service-less semantic recall.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-note", help="PreToolUse hook: refuse a Write/Edit that leaves a memory note's "
                                       "frontmatter unreadable (stdin hook JSON)",
                   description="PreToolUse hook for Write/Edit of memory notes: reads the hook JSON on stdin; "
                               "exit 2 with a reason refuses the write, exit 0 lets it through. Register it bare as "
                               "`cogscribe check-note` (no arguments).")

    pi = sub.add_parser("index", help="(re)build the recall index over a memory dir")
    pi.add_argument("--dir", default=None,
                    help="path to a memory/ dir of *.md notes (default: this project's Claude auto-memory store)")
    pi.add_argument("--resume", action="store_true",
                    help="embed only what is missing or changed (what the prompt hook starts detached when a build "
                         "outlasts COGSCRIBE_HOOK_BUDGET_S, default 10); a failure is recorded in the store's .cogscribe/index-error")

    pr = sub.add_parser("recall", help="semantic recall over a memory dir")
    pr.add_argument("query")
    pr.add_argument("--dir", default=None)
    pr.add_argument("-k", type=int, default=5)
    pr.add_argument("--json", action="store_true", help="emit hits as JSON")

    ph = sub.add_parser("hook", help="UserPromptSubmit hook: print semantic recall for the prompt (stdin JSON)")
    ph.add_argument("--dir", default=None)
    ph.add_argument("-k", type=int, default=3, help="at most this many note lines (relevance.select chooses them)")

    pp = sub.add_parser("pending", help="pending-store: sessions queued by the Stop hook for curation")
    pps = pp.add_subparsers(dest="pending_cmd", required=True)
    ppa = pps.add_parser("add", help="Stop hook: enqueue the finished session (stdin hook JSON); never blocks")
    ppa.add_argument("--dir", default=None)
    ppl = pps.add_parser("list", help="list queued sessions as JSON")
    ppl.add_argument("--dir", default=None)
    ppc = pps.add_parser("clear", help="drop queued sessions (all, or the given session ids)")
    ppc.add_argument("--dir", default=None)
    ppc.add_argument("ids", nargs="*", help="session ids to drop (default: all)")
    ppc.add_argument("--before", type=float, default=None, metavar="TS",
                     help="drop only entries queued at or before this epoch time (later re-queues stay)")

    pc = sub.add_parser("curate", help="apply a Claude-produced change-set (validated, git-committed)")
    pcs = pc.add_subparsers(dest="curate_cmd", required=True)
    pca = pcs.add_parser("apply", help="validate a change-set, print its diff, write it, commit it (undo: git revert)")
    pca.add_argument("changeset", help="path to change-set JSON, or - for stdin")
    pca.add_argument("--dir", default=None, help="the memory/ dir to apply into (default: auto-memory store)")
    pca.add_argument("--dry-run", action="store_true", help="print the diff; write nothing, commit nothing")
    pca.add_argument("--yes", action="store_true", help="deprecated: apply is the default")

    pcw = pcs.add_parser("sweep", help="read-only: list stale-memory candidates (dated lines, retired identifiers, "
                                         "link integrity; retired subjects with --subject)")
    pcw.add_argument("--dir", default=None, help="the memory/ dir to sweep (default: auto-memory store)")
    pcw.add_argument("--subject", action="store_true",
                     help="also pair notes matching a retirement marker with their nearest neighbours (loads the model)")
    pcw_mode = pcw.add_mutually_exclusive_group()
    pcw_mode.add_argument("--json", action="store_true", help="emit candidates as one JSON array")
    pcw_mode.add_argument("--ack", nargs="+", metavar="KEY", help="hide these candidate keys from later sweeps")

    pcf = pcs.add_parser("fix-links", help="rewrite [[links]] that match no note but loosely match exactly one, to "
                                           "that note's file stem; one commit (undo: git revert)")
    pcf.add_argument("--dir", default=None, help="the memory/ dir to fix (default: auto-memory store)")
    pcf.add_argument("--dry-run", action="store_true", help="print the diff; write nothing, commit nothing")

    pil = sub.add_parser("index-line", help="replace, add or drop a note's line in the store's MEMORY.md (no commit: "
                                            "the journal commits it at the next Stop)")
    pil.add_argument("note", help="the note file, relative to the store (e.g. project-x.md)")
    pil.add_argument("--dir", default=None, help="the memory/ dir (default: auto-memory store)")
    pil_op = pil.add_mutually_exclusive_group(required=True)
    pil_op.add_argument("--line", help="the index line: '- [Title](<note file>) - hook'; replaces the note's line, "
                                       "else is appended")
    pil_op.add_argument("--drop", action="store_true", help="remove every line linking the note")

    from cogscribe.auto import knobs_help

    pcu = pcs.add_parser("auto", help="curate the store's queued sessions with a headless claude (the Stop hook "
                                      "starts it detached)",
                         description="One automatic curation run: fix-links, then one headless `claude -p` with the "
                                     "cogscribe-curate skill over the settled unread text of the queued sessions, "
                                     "a long one in parts, one per run; a failure is recorded in "
                                     "the store's .cogscribe/auto-error, which `cogscribe hook` shows. Busy (another run holds a lock): "
                                     "exit 0. COGSCRIBE_AUTO=0 stops only the Stop hook's spawn.",
                         epilog=knobs_help(), formatter_class=argparse.RawDescriptionHelpFormatter)
    pcu.add_argument("--dir", default=None, help="the memory/ dir to curate (default: auto-memory store)")

    ps = sub.add_parser("setup", help="make this machine ready: download the model, install the Claude Code plugin, "
                                      "run a self-test (safe to run again; also the update step)")
    ps.add_argument("--check", action="store_true", help="only report: change and download nothing; exit 1 when not ready")
    ps.add_argument("--no-plugin", action="store_true", help="only the model and the self-test (CI)")

    args = p.parse_args(argv)
    if args.cmd == "setup":  # needs no store, and COGSCRIBE_DISABLE does not stop it
        from cogscribe import setup

        try:
            return setup.run(check=args.check, plugin=not args.no_plugin)
        except KeyboardInterrupt:
            print("\ncogscribe setup: interrupted; run it again to continue")
            return 130

    # COGSCRIBE_DISABLE kill switch: silences the ambient hook entrypoints only (recall hook +
    # Stop-hook enqueue + journal commit) — instant rollback without editing settings or restarting sessions.
    # Explicit commands (index/recall/curate/pending list|clear) stay live. Env read at use.
    ambient = args.cmd == "hook" or (args.cmd == "pending" and args.pending_cmd == "add")
    payload, bad_payload = {}, None
    if ambient:
        from cogscribe.state import switched_on

        if switched_on("DISABLE"):
            return 0
        import json

        try:
            payload = json.load(sys.stdin)
        except Exception as e:  # noqa: BLE001 — reported by the command below, once its store is known
            bad_payload = e

    if args.dir is None:  # global-hook mode: one registration serves every project with a store
        args.dir = default_memory_dir(_start_dir(payload)) if ambient else default_memory_dir()
        if args.dir is None:
            if ambient:
                return 0  # no store for this project — the hook stays silent, never blocks
            import sys

            print("cogscribe: no --dir given and no auto-memory store exists for this project", file=sys.stderr)
            return 2

    if args.cmd == "index":
        import sys

        from cogscribe.core import MemoryNoteError
        from cogscribe.state import state_dir
        from cogscribe.store import build_index, resume_index

        if args.resume:
            return resume_index(args.dir)
        try:
            n = build_index(args.dir)
        except (FileNotFoundError, ValueError, MemoryNoteError) as e:  # missing dir / bad env knob → clean error, not traceback
            print(f"cogscribe index: {e}", file=sys.stderr)
            return 1
        print(f"indexed {n} notes → {state_dir(args.dir)}")
    elif args.cmd == "recall":
        import sys

        from cogscribe.core import MemoryNoteError
        from cogscribe.store import recall

        try:
            hits = recall(args.dir, args.query, k=args.k)
        except (FileNotFoundError, ValueError, MemoryNoteError) as e:
            print(f"cogscribe recall: {e}", file=sys.stderr)
            return 1
        if args.json:
            import json

            print(json.dumps([h.__dict__ for h in hits], ensure_ascii=False, indent=2))
        elif not hits:
            print("(no sufficiently relevant memory)")
        else:
            for h in hits:
                print(f"{h.score:.3f}  [{h.type}] {h.name} — {h.description}")
    elif args.cmd == "hook":
        # A recall failure must NEVER block the user's prompt (exit 0, no traceback), and must never
        # vanish either: a stderr warning at exit 0 is invisible, so the reason goes to stdout (context).
        import sys
        import time

        # absolute: the detached build runs elsewhere, and index rows carry the path as given
        args.dir = os.path.abspath(args.dir)
        started, index_error = time.monotonic(), _index_error(args.dir)
        try:  # finally: the journal OFF line shows on every run with a store, skipped prompts included
            if bad_payload:
                raise bad_payload
            prompt = (payload.get("prompt") or "").strip()
            from cogscribe import shown

            if len(prompt) < 15 or prompt.startswith("/") or shown.is_notice(prompt):
                shown.advance(args.dir, payload)
                return 0
            if not Path(args.dir).is_dir():
                return 0  # no store: silent, like the global-hook mode without one
            from cogscribe import relevance
            from cogscribe.store import hook_budget, recall

            # a tenth of the budget stays for the interpreter's start, the search and the lines below
            found = recall(args.dir, prompt, k=None, floor=-1, deadline=started + 0.9 * hook_budget())
            start = _start_dir(payload)
            loaded = (start is not None and _is_session_store(args.dir, start)
                      and relevance.index_loaded(Path(start), Path(_main_root(start)), _projects_dir().parent))
            found = relevance.select(args.dir, prompt, found, args.k, loaded)
            out, meta = [], getattr(found, "meta", ())  # recall's Hits; a plain list (stub) has no rows
            for h in found:
                # collapse whitespace/newlines: a note's text is untrusted, and a raw newline would
                # inject a fake extra hit line into the agent's context (prompt injection via memory).
                name = " ".join(str(h.name).split())
                desc = " ".join(str(h.description).split())
                out.append(f"- [{h.type}] {name} — {desc} ({h.path}){_overdue(h.path)}{_retired(h.path, meta)}")
            off = None
            try:  # recorded rejections on the prompt's topic; a failure here leaves the hits as they are
                from cogscribe.rejections import surface

                out += surface(found)
            except Exception as e:  # noqa: BLE001
                off = _recall_off("rejection", e)
            # as late as possible: Claude Code writes a compaction's record up to 0.2 s after the fact
            known, state = shown.seen(args.dir, payload)
            out = [ln for ln in out if shown.digest(ln) not in known]
            if out:  # the header only over real hit lines: no hits keeps an off-topic prompt's context clean
                print(shown.HEADER)
                print("\n".join(out))
            shown.save(args.dir, payload, state)
            if off:
                print(off)
            if building := getattr(found, "building", None):
                print("cogscribe: index is still building ({}/{} notes)".format(*building))
            if getattr(found, "skipped", False):
                print("cogscribe: no recall for this prompt - the embedding model did not load in time")
        except BaseException as e:  # model/tokenizer load, index, a bad note, a Rust panic (PanicException is a BaseException)
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            core = sys.modules.get("cogscribe.core")
            hint = ""
            if core is not None and isinstance(e, core.MemoryNoteError):  # slipped past the write guard
                hint = f" Fix its frontmatter ({core.QUOTE_HINT})."
            print(_recall_off("semantic", e) + hint)
        finally:
            if index_error:
                print(f"cogscribe: index build failed - {index_error}")
            _journal_off(args.dir)
            _auto_off(args.dir)
        return 0
    elif args.cmd == "pending":
        import json
        import sys

        from cogscribe import pending

        if args.pending_cmd == "add":
            # Stop-hook semantics (like `hook`): any failure → warn on stderr, exit 0, never block
            # the auto curator's own session: no enqueue, no trigger ("0" is off, as for COGSCRIBE_DISABLE)
            curator = switched_on("CURATOR")
            data = payload
            try:
                if bad_payload:
                    raise bad_payload
                sid, tp = data.get("session_id"), data.get("transcript_path")
                if sid and tp and not curator:
                    pending.add(args.dir, sid, tp)
            except Exception as e:  # noqa: BLE001
                print(f"cogscribe pending: {e}", file=sys.stderr)
            try:  # its own try: a bad payload or queue error must not skip the commit
                from cogscribe import journal

                journal.stop(args.dir, data.get("session_id") if isinstance(data, dict) else None)
            except Exception as e:  # noqa: BLE001 — stop() never raises; an import failure still must not block
                print(f"cogscribe journal: {' '.join(str(e).split())[:300]}", file=sys.stderr)
            if not curator:
                try:  # its own try, after the journal: start a detached curator run when one is due
                    from cogscribe import auto

                    auto.maybe_spawn(args.dir, data.get("session_id") if isinstance(data, dict) else None)
                except Exception as e:  # noqa: BLE001 — maybe_spawn never raises; an import failure must not block
                    print(f"cogscribe auto: {' '.join(str(e).split())[:300]}", file=sys.stderr)
            return 0
        if args.pending_cmd == "list":
            print(json.dumps(pending.load(args.dir), ensure_ascii=False, indent=2))
        else:  # clear
            print(f"cleared {pending.clear(args.dir, args.ids or None, before=args.before)}")
    elif args.cmd == "curate" and args.curate_cmd == "sweep":
        import json
        import sys

        from cogscribe import sweep
        from cogscribe.core import MemoryNoteError

        if not Path(args.dir).is_dir():
            print(f"cogscribe curate sweep: memory dir does not exist: {args.dir}", file=sys.stderr)
            return 2
        if args.ack and args.subject:  # an ack run lists nothing; a silently dropped flag would mislead
            p.error("curate sweep: --subject is not allowed with --ack")
        if args.ack:
            if bad := [k for k in args.ack if not sweep.KEY.fullmatch(k)]:  # a prefix would be stored, never match
                for k in bad:
                    print(f"cogscribe curate sweep: not a candidate key (64 lowercase hex chars expected): {k}",
                          file=sys.stderr)
                return 2
            stored = sweep.ack(args.dir, args.ack)
            try:  # name what each key hides, acked ones included (a re-ack); model-free, so no retired-subject
                cur = {c["key"]: c for c in sweep.sweep(args.dir, include_acked=True)}
            except Exception as e:  # the keys are stored already: naming them is a courtesy, never a blocker
                print(f"cogscribe curate sweep: acked without naming candidates - {type(e).__name__}: "
                      f"{' '.join(str(e).split())[:300]}", file=sys.stderr)
            else:
                for k in dict.fromkeys(args.ack):
                    c = cur.get(k)
                    print(f"acked {k[:12]} {c['kind']} {c['name']}" if c else
                          f"acked {k[:12]} (no current candidate; a retired-subject key needs no --subject here)")
            print(f"acked {len(set(args.ack))} key(s); {stored} stored")
            return 0
        try:
            cands = sweep.sweep(args.dir, subject=args.subject)
        except (FileNotFoundError, ValueError, MemoryNoteError) as e:  # as `cogscribe recall`: clean error, exit 1
            print(f"cogscribe curate sweep: {e}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(cands, ensure_ascii=False, indent=2))
        elif cands:
            print(sweep.render(cands))
    elif args.cmd == "index-line":
        import sys

        from cogscribe.indexline import IndexLineError, index_line

        try:
            print(index_line(args.dir, args.note, None if args.drop else args.line))
        except IndexLineError as e:
            print(f"cogscribe index-line: {e}", file=sys.stderr)
            return 2
        except (TimeoutError, OSError) as e:  # the store lock busy or unopenable, an unwritable MEMORY.md
            print(f"cogscribe index-line: {e}", file=sys.stderr)
            return 1
    elif args.cmd == "curate" and args.curate_cmd == "auto":
        import sys

        from cogscribe import auto

        if not Path(args.dir).is_dir():
            print(f"cogscribe curate auto: memory dir does not exist: {args.dir}", file=sys.stderr)
            return 2
        return auto.run(args.dir)
    elif args.cmd == "curate" and args.curate_cmd == "fix-links":
        import sys

        from cogscribe.curate import CurateError, fix_links

        try:
            c = fix_links(args.dir, dry_run=args.dry_run, show=print)
        except CurateError as e:
            print(f"cogscribe curate fix-links: {e}", file=sys.stderr)
            return 1
        print(f"fixed {c['fixed']} link(s) in {c['notes']} note(s); left {c['ambiguous']} ambiguous, "
              f"{c['unmatched']} unmatched" + ("; dry run: nothing written" if args.dry_run and c["fixed"] else ""))
        for why in c["skipped"]:
            print(f"cogscribe curate fix-links: skipped, not parsed: {why}", file=sys.stderr)
    elif args.cmd == "curate":
        import sys

        from cogscribe.curate import CurateError, apply, load_changeset

        try:  # a bad change-set (untrusted LLM output) is a clean error, not a traceback
            cs = load_changeset(args.changeset)
            res = apply(args.dir, cs, dry_run=args.dry_run, show=lambda s: print(s or "(no textual diff)"))
            print("dry run: nothing written" if args.dry_run else "applied" if res else "no changes")
        except CurateError as e:
            print(f"cogscribe curate: {e}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
