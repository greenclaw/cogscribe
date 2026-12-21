"""List notes: a shared checklist note many sessions write, opted in by `list: true` in its frontmatter
(top level or under `metadata:`). Pure logic for `cogscribe check-note` (hygiene violations) and `cogscribe hook`
(overdue items on a recall hit). An item is a body line at column 0 starting with `- `:
`- <id>: <text> ... due: YYYY-MM-DD`; indented lines are free text except for the done-marker rule."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from cogscribe.core import MemoryNoteError, _split_frontmatter

_ID_CHARS = r"A-Za-z0-9._#/-"
_ITEM_ID = re.compile(rf"- ([A-Za-z0-9#][{_ID_CHARS}]*):")
_DUE = re.compile(r"\bdue:\s*(\d{4}-\d{2}-\d{2})\b", re.IGNORECASE)  # \s: a no-break space too
# Marker words are whole words that are not part of an id-like token (FIXED-auth, done-DONE stay ids);
# a trailing '.' ends a sentence ("DONE.") unless a word char follows it (FIXED.v2).
_DONE = re.compile(r"(?<![\w.#/-])(?:DONE|CLOSED|RESOLVED|FIXED|ГОТОВО|ЗАКРЫТО|СДЕЛАНО)(?![\w#/-]|\.\w)"
                   r"|[✅✔☑]|\[[xX]\]|~~")


def _meta_body(text: str) -> tuple[dict, str]:
    return _split_frontmatter(text.replace("\r\n", "\n"), Path("note.md"))


def _is_list(meta: dict) -> bool:
    nested = meta.get("metadata")
    return meta.get("list") is True or (isinstance(nested, dict) and nested.get("list") is True)


def is_list_note(text: str) -> bool:
    """True iff the frontmatter sets `list: true` (boolean). Unreadable frontmatter is not a list note."""
    try:
        return _is_list(_meta_body(text)[0])
    except MemoryNoteError:
        return False


def _items(body: str, first_line: int) -> list[tuple[int, str, list[str]]]:
    """(line number, item line, continuation lines) per column-0 `- ` line. Indented lines continue the
    last item; blank lines don't end the continuation, another non-indented line does."""
    items, open_ = [], False
    for n, line in enumerate(body.split("\n"), first_line):
        if line.startswith("- "):
            items.append((n, line, []))
            open_ = True
        elif line[:1] in (" ", "\t"):
            if open_:
                items[-1][2].append(line)
        elif line.strip():
            open_ = False
    return items


def _due(line: str) -> tuple[str | None, date | None]:
    m = _DUE.search(line)
    if not m:
        return None, None
    try:
        return m.group(1), date.fromisoformat(m.group(1))
    except ValueError:
        return m.group(1), None


def violations(text: str, before: str | None = None) -> list[str]:
    """One line per list-note rule broken by the resulting note `text` (empty for an ordinary note).
    `before` is the note on disk (None if absent): a list note may not lose its flag."""
    text = text.replace("\r\n", "\n")
    meta, body = _meta_body(text)
    if not _is_list(meta):
        return ["the 'list: true' flag cannot be removed — delete the note instead"] if (
            before is not None and is_list_note(before)) else []
    first = text.count("\n", 0, len(text) - len(body)) + 1  # file line number of the body's first line
    out, seen = [], {}
    for n, line, cont in _items(body, first):
        m = _ITEM_ID.match(line)
        iid = m.group(1) if m else None
        where = f"line {n} (item {iid})" if iid else f"line {n}"
        for t in [line, *cont]:
            d = _DONE.search(t)
            if d:
                out.append(f"{where}: done marker '{d.group(0)}' — delete the item instead of marking it closed "
                           "(git keeps history)")
                break
        if iid is None:
            out.append(f"{where}: item has no id — start it as '- <id>: <text>' "
                       f"(id: letters, digits, ._#/-; a name, not a position number)")
        elif iid.isdigit():
            out.append(f"{where}: id is digits only — a position number is not a stable id; use a name")
        elif iid.lower() in seen:
            other, on = seen[iid.lower()]
            out.append(f"{where}: id also used by item '{other}' on line {on} — merge the two items or rename one")
        else:
            seen[iid.lower()] = (iid, n)
        raw, due = _due(line)
        if raw is None:
            out.append(f"{where}: no 'due: YYYY-MM-DD' recheck date on the item line — add one "
                       f"(an event trigger may stay in the text, the date is still required)")
        elif due is None:
            out.append(f"{where}: due date '{raw}' is not a valid calendar date — fix it as YYYY-MM-DD")
    named = _named_ids(str(meta.get("description", "")), [s[0] for s in seen.values()])
    if len(named) >= 2:
        out.append(f"description names items {', '.join(repr(i) for i in named)} — "
                   f"describe what the list is for, never which items it holds")
    return out


def _named_ids(desc: str, ids: list[str]) -> list[str]:
    """The ids `desc` names as whole tokens, case-insensitive. A token boundary is anything but a letter,
    digit, '_' or '-' (so smoke/deploy-check names both, smoke-api doesn't name smoke). Longest ids match
    first and blank their span, so id deploy/api doesn't also count as id deploy."""
    named = []
    for iid in sorted(ids, key=len, reverse=True):
        pat = re.compile(rf"(?<![\w-]){re.escape(iid)}(?![\w-])", re.IGNORECASE)
        desc, n = pat.subn(lambda m: " " * len(m.group(0)), desc)
        if n:
            named.append(iid)
    return sorted(named, key=str.lower)


def overdue_ids(text: str, today: date) -> list[str]:
    """Ids of a list note's items whose due date is before `today` (in order, unique ignoring case); [] for other notes."""
    meta, body = _meta_body(text)
    if not _is_list(meta):
        return []
    ids, seen = [], set()  # case-insensitive, like the duplicate-id rule
    for _, line, _ in _items(body, 1):
        m, (_, due) = _ITEM_ID.match(line), _due(line)
        if m and due and due < today and m.group(1).lower() not in seen:
            seen.add(m.group(1).lower())
            ids.append(m.group(1))
    return ids


def overdue_suffix(text: str, today: date | None = None, cap: int = 5) -> str:
    """' — overdue: a, b +n more' for a recall hit line, or '' when nothing is overdue."""
    ids = overdue_ids(text, today or date.today())
    if not ids:
        return ""
    more = f" +{len(ids) - cap} more" if len(ids) > cap else ""
    return f" — overdue: {', '.join(ids[:cap])}{more}"
