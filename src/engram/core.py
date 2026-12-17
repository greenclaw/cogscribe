"""Note parsing + Generative-Agents-style scoring (recency / importance / relevance).

Pure logic, no model. The embedder lives in embed.py so this stays fast to import + test.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import yaml

INDEX_FILE = "MEMORY.md"  # the L1 index — a note store's one non-note file
_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---[ \t]*\n?(.*)\Z", re.DOTALL)

# Weighted SUM, not product. PLAN.md's shorthand said "recency×importance×relevance", but a pure
# product zeroes an old-but-critical fact ("we use Coolify not Vercel" doesn't decay). Generative
# Agents used a weighted sum precisely so one low component can't annihilate a note. These weights
# are the L1 auto-tune knobs (RESEARCH.md §6).
DEFAULT_WEIGHTS = {"relevance": 1.0, "importance": 0.5, "recency": 0.3}

# importance ∈ [0,1] by note type (PLAN: gotcha/feedback high, reference low).
_IMPORTANCE_BY_TYPE = {
    "feedback": 1.0,
    "gotcha": 1.0,
    "user": 0.9,
    "decision": 0.7,
    "project": 0.7,
    "reference": 0.4,
}
_DEFAULT_IMPORTANCE = 0.6
_DEFAULT_TYPE = "reference"

# Retirement markers: a note saying something was switched off. Word-start boundary, open end (inflections).
# Not "removed"/"disabled": too common for unrelated meanings. Lives here (pure) so the check-note hot path
# needs no numpy/embedder import; sweep.py re-exports it.
RETIREMENT = re.compile(
    r"\b(?:decommission\w*|switched\s+off|shut\s+down|turned\s+off|torn\s+down|retired|sunset|deprecated"
    r"|no\s+longer\s+(?:used|in\s+use|exists|available)"
    r"|выключ\w*|отключ\w*|выведен\w*\s+из\s+эксплуатации|снят\w*\s+с\s+эксплуатации|списан\w*)",
    re.IGNORECASE,
)
RETIRES_MIN = 4  # shorter identifiers match too much to be a precise signal
RETIRES_HINT = ("list the retired system's concrete identifiers (hosts, IPs, file names, cluster or bucket names, "
                "URLs) as `retires: [...]`, or write `retires: []` when nothing concrete was retired")


# Well-known credential formats a note must never hold (check-note and curate apply refuse them). Left-anchored,
# fixed prefixes only: a generic high-entropy rule would trip on sha256 digests and ids. sk-: 20+ chars with no
# hyphen after the known prefixes, or 40+ with hyphens and a digit (real keys' base64url bodies hold "-"); slugs like
# "task-notification" or "sk-learn-notes" stay clear.
SECRET = re.compile(
    r"(?P<private_key>-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----)"
    r"|(?P<aws_access_key_id>(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9]))"
    r"|(?P<github_token>(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{20,}))"
    r"|(?P<slack_token>(?<![A-Za-z0-9])xox[abprs]-[A-Za-z0-9-]{10,})"
    r"|(?P<api_key_sk>(?<![A-Za-z0-9])sk-(?:(?:ant-(?:api|admin)\d+-|ant-|proj-|svcacct-|admin-)?[A-Za-z0-9_]{20,}"
    r"|(?=[A-Za-z0-9_-]*[0-9])[A-Za-z0-9_-]{40,}))"
    r"|(?P<google_api_key>(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35})"
)


def secret_error(text: str, path) -> str | None:
    """Why a note can't hold this text (it carries a credential), or None. Names the rule, never the value."""
    m = SECRET.search(text)
    if not m:
        return None
    return (f"{Path(path).name}: holds what looks like a secret ({m.lastgroup.replace('_', ' ')}); store a reference "
            "instead (the secret's name in the owner's keyring), never the value")


class MemoryNoteError(Exception):
    """A note has invalid frontmatter. Fail-loud policy: corrupt curated data must surface with the
    offending filename, never be silently skipped nor crash with a cryptic yaml/float traceback."""


@dataclass
class Note:
    path: Path
    name: str
    description: str
    type: str
    body: str
    importance: float | None = None  # explicit frontmatter override
    updated: date | None = None      # explicit frontmatter date; index falls back to mtime
    invalidated_by: str | None = None  # set by a curator INVALIDATE; suppresses the note from recall
    retires: list[str] | None = None   # identifiers of a retired system; None = no `retires` key


def default_importance(note_type: str) -> float:
    return _IMPORTANCE_BY_TYPE.get(note_type, _DEFAULT_IMPORTANCE)


def note_importance(note: Note) -> float:
    return note.importance if note.importance is not None else default_importance(note.type)


def recency_decay(updated: date, now: date, half_life_days: float = 90.0) -> float:
    """Ebbinghaus-style: 1.0 today, halves every `half_life_days`. Never negative."""
    dt = max((now - updated).days, 0)
    return math.pow(0.5, dt / half_life_days)


def score(relevance: float, importance: float, recency: float, weights=DEFAULT_WEIGHTS) -> float:
    return (
        weights["relevance"] * relevance
        + weights["importance"] * importance
        + weights["recency"] * recency
    )


def _coerce_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _split_frontmatter(text: str, path: Path) -> tuple[dict, str]:
    # The closing `---` must be line-anchored (\n---\n), so a '---' inside a frontmatter value can't
    # truncate it. Frontmatter that parses to a non-dict (e.g. a leading '---' horizontal rule) is NOT
    # frontmatter — keep the whole text as body rather than silently discarding it.
    m = _FRONTMATTER.match(text)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1))
    except yaml.YAMLError as e:
        raise MemoryNoteError(f"{path.name}: invalid YAML frontmatter — {str(e).splitlines()[0]}") from e
    if not isinstance(meta, dict):
        return {}, text
    return meta, m.group(2)


def parse_note(path: Path) -> Note:
    path = Path(path)
    return parse_text(path.read_text(encoding="utf-8"), path)


QUOTE_HINT = ('quote the value: description: "..." (escape inner double quotes as \\") '
              "or description: '...' (double inner single quotes)")


def frontmatter_error(text: str, path: Path) -> str | None:
    """Why engram can't read this note as written, or None. Stricter than parse_note: a name/description/
    type that YAML turns into a non-string (`description: no` → False, a date) is silently mangled
    there, so it is an error here — the PreToolUse guard refuses the write before it lands."""
    path = Path(path)
    try:
        parse_text(text, path)
        meta, _ = _split_frontmatter(text, path)
    except MemoryNoteError as e:
        return f"{e}; {QUOTE_HINT}"
    cut = _comment_cut(_FRONTMATTER.match(text.replace("\r\n", "\n")).group(1)) if meta else None
    if cut:
        return (f"{path.name}: unquoted '{cut}' contains ' #', which YAML reads as a comment and drops the rest; "
                f"if the '#' is part of the text, {QUOTE_HINT}")
    for key in ("name", "description", "type"):
        if key in meta and not isinstance(meta[key], str):
            return (f"{path.name}: '{key}' parses as {type(meta[key]).__name__} "
                    f"{meta[key]!r}, not text; {QUOTE_HINT}")
    if err := meta_retires_error(meta):
        return f"{path.name}: {err}"
    nested = meta.get("metadata") or {}
    if ("retires" not in meta and "retires" not in nested and meta.get("invalidated_by") is None
            and (RETIREMENT.search(str(meta.get("description", ""))) or RETIREMENT.search(_split_frontmatter(text, path)[1]))):
        return f"{path.name}: the note records a retirement but has no 'retires' field; {RETIRES_HINT}"
    return None


def meta_retires_error(meta: dict) -> str | None:
    """retires_error over a frontmatter mapping's `retires`, top level and under `metadata:`."""
    nested = meta.get("metadata")
    for where in (meta, nested if isinstance(nested, dict) else {}):
        if "retires" in where and (err := retires_error(where["retires"])):
            return err
    return None


def retires_error(value) -> str | None:
    """Why a `retires` value is invalid, or None: a list of strings, each at least RETIRES_MIN chars."""
    if not isinstance(value, list) or not all(isinstance(s, str) for s in value):
        return f"'retires' must be a list of strings, got {value!r:.60}; {RETIRES_HINT}"
    short = [s for s in value if len(s.strip()) < RETIRES_MIN]
    if short:
        return (f"'retires' entries must be at least {RETIRES_MIN} characters (a specific identifier, never a "
                f"generic word), got {short!r:.60}")
    return None


def _comment_cut(front: str) -> str | None:
    """The name/description key whose unquoted (plain) value a ` #` comment truncates, or None. Uses
    YAML's own scanner: a plain scalar ends where a comment starts, so the rest of its last line is
    looked at. A comment after `type:` is allowed — there it's a real comment, not lost text."""
    lines, toks = front.splitlines(), list(yaml.scan(front))
    for i, t in enumerate(toks[:-3]):
        k, colon, v = toks[i + 1], toks[i + 2], toks[i + 3]
        if (isinstance(t, yaml.KeyToken) and isinstance(k, yaml.ScalarToken) and k.value in ("name", "description")
                and isinstance(colon, yaml.ValueToken) and isinstance(v, yaml.ScalarToken) and v.plain
                and v.end_mark.line < len(lines)
                and lines[v.end_mark.line][v.end_mark.column:].lstrip().startswith("#")):
            return k.value
    return None


def parse_text(text: str, path: Path) -> Note:
    meta, body = _split_frontmatter(text, path)
    if "metadata" in meta and not isinstance(meta["metadata"], (dict, type(None))):
        raise MemoryNoteError(f"{path.name}: 'metadata' must be a mapping (indented 'type: ...' under it)")
    note_type = meta.get("type") or (meta.get("metadata") or {}).get("type") or _DEFAULT_TYPE

    importance = meta.get("importance")
    if importance is not None:
        try:
            importance = float(importance)
        except (TypeError, ValueError):
            raise MemoryNoteError(f"{path.name}: 'importance' must be a number 0–1, got {repr(importance)[:40]}") from None

    # str-coerce name/type/description: yaml turns `name: 2026-07-01`→date, `description: no`→False, which
    # otherwise crash json.dumps in the index or print as 'False' in context.
    invalidated_by = meta.get("invalidated_by")
    # Top-level wins when present, even if empty; otherwise the metadata: copy (`is not None`, not `or`).
    retires = meta.get("retires")
    if retires is None:
        retires = (meta.get("metadata") or {}).get("retires")
    if retires is not None:
        # ponytail: lenient here like name/description (check-note and curate refuse a bad value at write time);
        # a non-list keeps the field present but empty, short entries never match.
        retires = [s.strip() for s in retires if isinstance(s, str) and len(s.strip()) >= RETIRES_MIN] \
            if isinstance(retires, list) else []
    return Note(
        path=path,
        name=str(meta.get("name", path.stem)),
        description=str(meta.get("description", "")),
        type=str(note_type),
        body=body,
        importance=importance,
        updated=_coerce_date(meta.get("updated")),
        invalidated_by=str(invalidated_by) if invalidated_by is not None else None,
        retires=retires,
    )
