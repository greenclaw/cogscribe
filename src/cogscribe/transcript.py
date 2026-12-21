"""The curator's extract of a session transcript (Claude Code's JSONL): what was said, in order, from a byte offset.

Kept: user and assistant texts, with their time and role; messages the owner typed while Claude worked (`queued_command`
attachments of human origin; the copy is dropped when the same message follows as a user record); the owner's words
inside tool results (AskUserQuestion answers, the reason given when refusing a tool call); other failed tool results cut
to ERROR_CUT. Everything else is dropped: successful tool results, thinking, system reminders, other attachments,
command output, task notifications, messages of other Claude sessions, meta, compaction-summary and sidechain records.
A message a tool typed into the terminal for another agent is kept under a role of its own: never the owner's word.

Offsets are byte positions of line starts. Text is settled when its record is not younger than a cutoff; reading stops at
the first younger record, so a part is always one contiguous byte range.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import NamedTuple

ERROR_CUT = 500  # chars kept of a failed tool result
READ_CAP = 5_000_000  # bytes unread() reads at most: it runs in every Stop hook, over transcripts of 200 MB
# ponytail: lines searched for the user record repeating a queued message (30 at most in 3849 real transcripts)
COPY_LINES = 200
CUT_MARK = "\n[... cut by Cogscribe: this record alone is over the run's size limit; the raw transcript holds all of it]\n\n"
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
OUTPUT = ("<task-notification", "<local-command-stdout", "<local-command-stderr", "<local-command-caveat",
          "<bash-stdout", "<bash-stderr",  # user records Claude Code writes itself
          "Another Claude session sent a message", "<cross-session-message", "<teammate-message", "<agent-message")
# heads of messages a tool typed into the terminal for another agent (their records have a human origin): agent-deck's
# own four, the one agents write themselves, and a notice that says so
AGENT = re.compile(r"\s*(?:<pasted_content[^>]*>\s*)?\[(?:agent-deck from:|INBOX\]|HEARTBEAT\]|CONDUCTOR RECOVERY\]|from "
                   r"|[^\]\n]*\] automatic notice, not from the owner)")
# up to the closing tag with the same id when there is one: the pasted text itself may hold a bare closing tag
PASTED = re.compile(r"<pasted_content( id=[^>]*)>.*?</pasted_content\1>|<pasted_content\b[^>]*>.*?</pasted_content>", re.S)
REFUSED, REASON = "The user doesn't want to proceed with this tool use", "the user said:"
ANSWERED = ("Your questions have been answered:", "The user answered:")


class Part(NamedTuple):
    text: str
    end: int  # the first byte not read
    more: bool  # stopped at the size limit, so settled text follows
    bad: int  # complete lines that are no JSON


class _Capped(Exception):
    pass


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text") \
        if isinstance(content, list) else ""


def _origin(r: dict):
    return r["origin"].get("kind") if isinstance(r.get("origin"), dict) else None


def _user(text: str):
    """(role, text) of a message from the terminal: another agent's is no word of the user, but what stands around a
    pasted one is (a "yes" typed after it)."""
    rest, pos = [], 0
    if text.lstrip().startswith("<pasted_content") or not AGENT.match(text):
        for m in PASTED.finditer(text):
            if AGENT.match(m[0]):
                rest += [text[pos:m.start()], m[0]]
                pos = m.end()
    for t in (*rest, text[pos:]):
        yield ("another agent, not the user" if AGENT.match(t) else "user"), t


def _said(r: dict):
    """(role, text) of everything one record says."""
    if r.get("isMeta") or r.get("isCompactSummary") or r.get("isSidechain"):
        return
    if r.get("type") == "attachment":
        a = r.get("attachment")
        if isinstance(a, dict) and a.get("type") == "queued_command" and _origin(a) == "human":
            yield from _user(_text(a.get("prompt")))
        return
    if r.get("type") not in ("user", "assistant") or not isinstance(r.get("message"), dict):
        return
    content = r["message"].get("content")
    text = _text(content)
    if r["type"] == "assistant":
        yield "assistant", text
        return
    if (kind := _origin(r)) == "human" or (kind is None and not text.lstrip().startswith(OUTPUT)):
        yield from _user(text)
    results = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"] \
        if isinstance(content, list) else []
    raw = r.get("toolUseResult")
    answers = raw.get("answers") if isinstance(raw, dict) and "questions" in raw else None
    if results and isinstance(answers, dict) and answers:  # a call nested in the REPL tool has them only here
        notes = raw.get("annotations") if isinstance(raw.get("annotations"), dict) else {}
        yield "user, answering questions", "\n".join(
            f"Q: {q}\nA: {a}" + (f"\nNote: {n['notes']}" if isinstance(n := notes.get(q), dict) and n.get("notes") else "")
            for q, a in answers.items())
        return
    for b in results:
        t = _text(b.get("content"))
        if not b.get("is_error"):
            if t.startswith(ANSWERED):
                yield "user, answering questions", t
        elif t.startswith(REFUSED) and REASON in t:
            yield "user, refusing a tool call", t.partition(REASON)[2]
        else:
            yield "failed tool call", t if len(t) <= ERROR_CUT else t[:ERROR_CUT] + " [... cut]"


def render(r) -> str:
    """One record as extract text, "" when it says nothing."""
    if not isinstance(r, dict):
        return ""
    said = [(role, REMINDER.sub("", t).strip()) for role, t in _said(r)]
    return "".join(f"[{r.get('timestamp') or 'no time'} {role}]\n{t}\n\n" for role, t in said if t)


def _time(r) -> float | None:
    try:
        return datetime.fromisoformat(r["timestamp"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return None


def _settled(f, offset: int, cutoff: float | None, end: int | None, cap: int | None = None):
    """(line start, line end, record, its time, its text) of each settled line of `f` from `offset` (to `end`); the
    record is None for a line that is no JSON. `cutoff` None: every line is settled. Raises _Capped after `cap` bytes."""
    f.seek(offset)
    pos, held = offset, []
    while end is None or pos < end:
        left = -1 if cap is None else offset + cap - pos
        if left == 0:
            raise _Capped
        line = f.readline(left)
        if not line:
            return
        try:
            r = json.loads(line) if line.strip() else {}
        except ValueError:
            if not line.endswith(b"\n"):  # cut by the cap, or still being written
                if len(line) == left:
                    raise _Capped from None
                return
            r = None
        ts, text = _time(r), render(r)
        if cutoff is not None and ts is not None and ts > cutoff:
            return
        start, pos = pos, pos + len(line)
        held.append((start, pos, r, ts, text))
        if cutoff is None or ts is not None or not (text or held[1:]):  # a text of unknown age waits for a later
            yield from held  # settled record: the file is written in order
            held = []


def unread(path, offset: int, cutoff: float | None, end: int | None, enough: int) -> tuple[bool, float | None]:
    """(whether at least `enough` chars of settled text follow `offset`, the time of the first settled record there).
    Reads no further than needed to tell, READ_CAP bytes at most; undecided by then counts as yes."""
    chars, first = 0, None
    with open(path, "rb") as f:
        try:
            for _, _, r, ts, text in _settled(f, offset, cutoff, end, READ_CAP):
                first = ts if first is None else first
                chars += len(text) or r is None  # a line that is no JSON is for part() to report
                if chars >= enough:
                    return True, first
        except _Capped:
            return True, first
    return False, first


def part(path, offset: int, cutoff: float | None, end: int | None, room: int, whole: bool) -> Part:
    """The settled text from `offset` (to `end`) that fits `room` chars, up to a record boundary. A first record that
    alone does not fit is cut, with a mark, when `whole` (room is a whole run's limit); else it is left for a later run."""
    out, used, pos, bad = [], 0, offset, 0
    with open(path, "rb") as f, open(path, "rb") as ahead:
        for _, stop, r, _, text in _settled(f, offset, cutoff, end):
            bad += r is None
            if text and _repeated(ahead, stop, r):
                text = ""
            if used + len(text) > room:
                if used or not whole:
                    return Part("".join(out), pos, True, bad)
                text = text[:max(room - len(CUT_MARK), 0)] + CUT_MARK
            out.append(text)
            used += len(text)
            pos = stop
    return Part("".join(out), pos, False, bad)


def _repeated(f, pos: int, r: dict) -> bool:
    """Whether `r` is a queued message that also follows `pos` as a user record: the one its source_uuid names, or,
    without that id, one with the same text (the same short answer given twice is two messages)."""
    if r.get("type") != "attachment":
        return False
    a = r["attachment"]
    f.seek(pos)
    for _ in range(COPY_LINES):
        if not (line := f.readline()):
            break
        try:
            u = json.loads(line)
        except ValueError:
            continue
        if not isinstance(u, dict) or u.get("type") != "user" or not render(u):
            continue
        if (u.get("uuid") == a["source_uuid"] if a.get("source_uuid") else
                _text((u.get("message") or {}).get("content")).strip() == _text(a.get("prompt")).strip()):
            return True
    return False
