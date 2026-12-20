"""Reads one run's output directory: what the model saw, what it did, what it used. Standard library only."""
import json
import re

LIMIT = re.compile(r"usage limit|limit reached|hit your limit|invalid bearer|authenticat|credit balance", re.I)
EDITS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}


def transcript(out, session_id, earlier=()):
    """Entries of one session, its subagents' files included. Without an id (a killed run): the file not seen before."""
    root = out / "transcripts"
    files = [f for f in root.rglob("*.jsonl") if session_id and session_id in str(f.relative_to(root))]
    if not session_id:
        files = [f for f in (root / "-home-u-proj").rglob("*.jsonl") if not any(e in str(f) for e in earlier)]
    rows = []
    for f in sorted(files):
        for line in f.read_text(errors="replace").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:  # a killed session can leave half a line
                continue
    return rows


def seen(rows):
    """(index text loaded from MEMORY.md, texts of the prompt hook)."""
    index, hooks = "", []
    for r in rows:
        a = r.get("attachment") or {}
        if a.get("type") == "instructions":
            index += "".join(f.get("content", "") for f in a.get("files", []) if f.get("type") == "AutoMem")
        if a.get("hookEvent") == "UserPromptSubmit":
            hooks.append(a.get("content") or a.get("stdout") or f"({a.get('type')})")
    return index, hooks


def calls(rows):
    """Tool calls in order: (name, input)."""
    found, ids = [], set()
    for r in rows:
        content = (r.get("message") or {}).get("content")
        if r.get("type") != "assistant" or not isinstance(content, list):
            continue
        for b in content:
            if b.get("type") == "tool_use" and b["id"] not in ids:
                ids.add(b["id"])
                found.append((b["name"], b.get("input") or {}))
    return found


def usage(result):
    """Tokens of a whole session: modelUsage, since `usage` can cover the last request only."""
    total = {"fresh": 0, "cache_read": 0, "cache_write": 0, "output": 0}
    for m in ((result or {}).get("modelUsage") or {}).values():
        total["fresh"] += m.get("inputTokens") or 0
        total["cache_read"] += m.get("cacheReadInputTokens") or 0
        total["cache_write"] += m.get("cacheCreationInputTokens") or 0
        total["output"] += m.get("outputTokens") or 0
    return total


def queued(store, session_id):
    """engram's Stop hook put this session into its queue: proof that its hooks were active, also when the prompt hook had
    nothing to say (Claude Code's transcript has no entry for a hook without output)."""
    try:
        return session_id in json.loads((store / ".engram" / "pending.json").read_text())
    except (OSError, ValueError):
        return False


def admit(cond, rows, turns, has_store, hooked=False):
    """Why a run does not count, or None. A timeout is an outcome, an API error is not. A C2 run whose prompt hook found
    nothing, was late or was cancelled counts: that is engram's own behaviour."""
    for t in turns:
        r = t["result"]
        if t["stderr"] == "timeout":
            continue
        if r is None:
            return f"no result: {t['stderr'][-200:]}"
        if r.get("is_error"):
            return f"api error: {str(r.get('result'))[:200]}"
    index, hooks = seen(rows)
    ours = [h for h in hooks if "engram" in h]
    # a killed session never reaches the Stop hook; then only the prompt hook's output can prove that engram was active
    if cond == "C2" and not hooked and not (ours and any(t["stderr"] == "timeout" for t in turns)):
        return f"C2 without engram's hooks: {hooks}"
    if any("recall is OFF" in h for h in ours):
        return "recall is OFF"
    if cond != "C2" and hooks:
        return "hook output in a condition without engram"
    if cond == "C0" and index:
        return "C0 with a memory index"
    if cond != "C0" and has_store and not index:
        return f"{cond} without a memory index"
    return None


def task_row(rows, turn, needed):
    index, hooks = seen(rows)
    done = calls(rows)
    first = next((i for i, (name, _) in enumerate(done) if name in EDITS), None)
    inputs = [json.dumps(i) for _, i in done]
    hook = "\n".join(hooks)
    return {
        "timeout": turn["stderr"] == "timeout", "calls": len(done),
        "calls_before_edit": len(done) if first is None else first, "edited_by_tool": first is not None,
        # a killed session reports nothing: unknown, not zero
        "tokens": usage(turn["result"]) if turn["result"] else dict.fromkeys(usage(None)), "wall_s": turn["wall_s"],
        "api_s": round((turn["result"].get("duration_api_ms") or 0) / 1000, 2) if turn["result"] else None,
        "hook_s": round(sum((r.get("attachment") or {}).get("durationMs") or 0 for r in rows
                            if (r.get("attachment") or {}).get("hookEvent") == "UserPromptSubmit") / 1000, 2),
        "hook_recall": "engram semantic recall" in hook,
        "hook_notes": re.findall(r"/memory/([^/)\s]+)\.md\)", hook), "hook_chars": len(hook),
        "needed": {s: {"index": f"({s}.md)" in index, "hook": f"/{s}.md" in hook,
                       "read": any(f"{s}.md" in i for i in inputs)} for s in needed},
        "memory_reads": sum("/memory/" in i for i in inputs),
    }


def curator(step):
    """Summary of one `engram curate auto` run from its log; `void` says why it does not count."""
    c, result = step["curate"], None
    for line in c["log"].splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("type") == "result":
            result = r
    void = None
    if c["code"] != 0:
        void = f"curate auto exit {c['code']}: {c['stderr'][-200:]}"
    elif result is None:
        void = f"no completed curator run in auto.log: {c['log'][-200:]}"
    elif result.get("is_error"):
        void = f"curator error: {str(result.get('result'))[:200]}"
    return {"void": void, "tokens": usage(result), "wall_s": c["wall_s"], "turns": (result or {}).get("num_turns")}


def changed(store, start=None):
    """Notes that are new or different from the ones in `start`, the index left out."""
    found = []
    for f in sorted(store.rglob("*.md")) if store.is_dir() else []:
        before = start / f.relative_to(store) if start else None
        if f.name != "MEMORY.md" and not (before and before.is_file() and before.read_bytes() == f.read_bytes()):
            found.append(f)
    return found


def stored(store, patterns, start=None):
    """Names of live notes that state the fact (every pattern matches); a note already in `start` unchanged is skipped.
    A pattern match, not a judgement: a note that states the fact in other words is missed."""
    texts = {f.name: f.read_text(errors="replace") for f in changed(store, start)}
    return [n for n, t in texts.items() if "invalidated_by:" not in t and all(re.search(p, t, re.I | re.S) for p in patterns)]


def used(done):
    """(sessions and curator runs, tokens) of everything a container did, for the ceilings; void runs included."""
    spent = [usage(s["turns"][-1]["result"]) for s in done if s.get("turns")] + [curator(s)["tokens"] for s in done if s.get("curate")]
    return len(spent), {k: sum(t[k] for t in spent) for k in usage(None)}
