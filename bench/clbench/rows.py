"""From evidence to a row, and the rules by which a row does not count. Pure functions, no Docker."""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "value"))
import metrics  # noqa: E402

# "You've hit your 5-hour limit": Claude Code names the window; the pattern of bench/value does not know that form.
LIMIT = re.compile(metrics.LIMIT.pattern + r"|hit your (?:[\w-]+ ){1,3}limit|rate.?limit|quota|not logged in|overloaded|observer stopped|auth_invalid", re.I)
NOT_READY = re.compile(r"^engram: (?:no recall for this prompt|index is still building).*\n?", re.M)
KINDS = ("fresh", "cache_read", "cache_write", "output")


def events(stdout):
    found = []
    for line in stdout.splitlines():
        try:
            found.append(json.loads(line))
        except ValueError:
            continue
    return [e for e in found if isinstance(e, dict)]


def call(result):
    """What one start of Claude Code came to. `usage` covers the whole session up to here. `error` is one of a few fixed words, because it
    ends up in a published row; `limit` is read from error text only, never from an answer that happens to mention a quota."""
    seen = events(result["stdout"])
    final = next((e for e in reversed(seen) if e.get("type") == "result"), None)
    session = next((e.get("session_id") for e in seen if e.get("subtype") == "init"), None)
    text = "".join(b.get("text", "") for e in seen if e.get("type") == "assistant" for b in (e.get("message") or {}).get("content") or []
                   if isinstance(b, dict) and b.get("type") == "text")
    error, told = None, result["stderr"]
    if result["code"] is None:
        error = "timeout"
    elif final is None:
        error = "no result"
    elif final.get("is_error") or final.get("subtype") != "success":
        error, told = "an error result", f"{final.get('result')} {final.get('errors')} {told}"
    elif result["code"]:
        error = "a result, but a bad exit"
    # Out of time while the model was at work, with no trouble at the API: the model's own failure, no reason to ask again.
    own = error == "timeout" and any(e.get("type") == "assistant" for e in seen) and not any(e.get("subtype") == "api_retry" for e in seen)
    return {"session": session, "error": error, "limit": bool(error and LIMIT.search(told)), "own": own, "usage": metrics.usage(final) if final else None, "text": text}


def minus(a, b):
    return {k: a[k] - b[k] for k in KINDS}


def observed(old, new):
    """Tokens of claude-mem's observer between two looks at its state."""
    return {k: sum(n[i + 1] - old["calls"].get(m, [0] * 5)[i + 1] for m, n in new["calls"].items()) for i, k in enumerate(KINDS)}


def spent(arm, old, new):
    """Tokens of the tool's own processing between two looks, for an attempt that failed."""
    if arm == "claude-mem":
        return observed(old, new)
    ran = arm == "engram" and new["curator"] and new["curator"]["uuid"] != (old["curator"] or {}).get("uuid")
    return metrics.usage(new["curator"] if ran else None) if arm == "engram" else None


def transcript(text):
    return events(text)


def shown(rows):
    """What the hooks put into the context, and how much of the memory index Claude Code loaded."""
    index, hooks, slowest, silent = 0, [], 0, 0
    for r in rows:
        a = r.get("attachment") or {}
        if a.get("type") == "instructions":
            index += sum(len(f.get("content", "")) for f in a.get("files", []) if f.get("type") == "AutoMem")
        if a.get("type") not in ("hook_additional_context", "hook_success"):
            continue
        slowest = max(slowest, a.get("durationMs") or 0)
        text = a.get("content") or a.get("stdout") or ""
        text = "\n".join(text) if isinstance(text, list) else str(text)
        if NOT_READY.search(text):  # engram says that it had no time: no context for Claude, whatever its length
            silent += not re.search(r"^- \[", text, re.M)
            text = NOT_READY.sub("", text)
        if text.strip() and not (a["type"] == "hook_success" and text.lstrip().startswith("{")):  # JSON: its context is a record of its own
            hooks.append({"event": a.get("hookEvent"), "text": text})
    return {"index_chars": index, "hooks": hooks, "slowest_ms": slowest, "no_recall": silent}


def has_verdict(rows, feedback):
    """The verdict stands in a user record of the session."""
    for r in rows:
        content = (r.get("message") or {}).get("content")
        if r.get("type") != "user" or not content:
            continue
        text = content if isinstance(content, str) else "\n".join(b.get("text", "") for b in content if isinstance(b, dict))
        if feedback in text:
            return True
    return False


def note_change(before, after):
    return {"added": len(after.keys() - before.keys() - {"MEMORY.md"}),
            "changed": sum(before[n] != after[n] for n in before.keys() & after.keys() - {"MEMORY.md"}),
            "removed": len(before.keys() - after.keys() - {"MEMORY.md"}), "index": before.get("MEMORY.md") != after.get("MEMORY.md")}


def unready(arm, e):
    """Why an answered question must not be graded, or None. Decided before anybody knows the grade, so it may be asked again."""
    s = e["settled"]
    if s["error"]:  # first, because it can be the reason why the wait ran out
        return f"the tool's processing failed: {s['error']}"
    if not s["ended"]:
        return "the wait for the tool's processing ran out"
    if arm == "engram":
        if not e["tool"]["recalled"]:  # its own record of the session; the transcript has none of a hook that printed nothing
            return "engram inactive: its prompt hook did not run in this session"
        if not e["tool"]["queued"]:
            return "engram inactive: its Stop hook did not queue this session"
    elif arm == "claude-mem":
        t = e["tool"]["session"]
        if not t or not t["prompts"]:
            return "claude-mem inactive: it does not know this session"
        if not t["calls"]:
            return "claude-mem inactive: its observer made no model call for this session"
        if not any(h["event"] == "SessionStart" and "claude-mem" in h["text"].lower() for h in e["shown"]["hooks"]):
            return "claude-mem inactive: nothing from its session start hook in the context"
    if arm != "stateless" and e["index_before"] and not e["shown"]["index_chars"]:
        return "the memory index was not loaded"
    return said(arm, e)


def void(arm, e):
    """Why a graded question does not count yet, or None: its verdict turn and the processing are then repeated."""
    v = e.get("verdict")
    if not v:
        return "no verdict turn"
    if v["error"]:
        return f"api error in the verdict turn: {v['error']}"
    if v["session"] != e["session"] or not v["seen"]:
        return "the verdict did not reach the question's session"
    p = e.get("processing")
    if arm in ("engram", "claude-mem"):
        if not p:
            return "the tool's processing did not run"
        if p["error"]:
            return f"the tool's processing failed: {p['error']}"
        if not p["ended"]:
            return "the wait for the tool's processing ran out"
    if arm == "engram" and not e["tool"]["curated"]:
        return "engram inactive: no finished curator run for this session"
    return said(arm, e)


def said(arm, e):
    """What the hooks' own words tell against the arm."""
    texts = [h["text"] for h in e["shown"]["hooks"]]
    if arm == "engram" and any(re.search(r"(recall|auto-curation|journal) is OFF|index build failed", t) for t in texts):
        return "engram reported a failure of its own"
    if arm in ("builtin", "stateless") and texts:
        return "output of a hook in an arm without a tool"
    if arm == "stateless" and e["shown"]["index_chars"]:
        return "a memory index in the stateless arm"
    return None


def trouble(old, new):
    """claude-mem between two looks at its state: (what went wrong in its observer, inputs it dropped by its own rules)."""
    before, after = old["status"], new["status"]
    # An evicted input was given up before, when its batch was; that log line counts it.
    lost = {k: v - before.get(k, 0) for k, v in after.items() if k.endswith("Total") and k != "evictedParkedObserverInputsTotal" and v > before.get(k, 0)}
    lost.update(Counter(new["drops"]) - Counter(old["drops"]))
    return "; ".join(Counter(new["faults"]) - Counter(old["faults"])) or None, lost
