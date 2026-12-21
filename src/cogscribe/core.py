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
# check-note asks for `retires` only when a line matching RETIREMENT also names something identifier-shaped
# (feature toggles and API deprecations write freely): an IPv4 address, a URL, a hostname (1+ dots, a TLD of 2+
# letters that is not a file extension, 4+ letters in all, so e.g./i.e. and Node.js stay out), a path with "/"
# whose last component has an extension, or a token ending in a config/key extension.
_IPV4 = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?!\w|\.\d)")
_URL = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://\S")
_HOST = re.compile(r"(?<![\w.-])(?:[A-Za-z0-9-]+\.)+([A-Za-z]{2,})(?![\w-]|\.\w)")
_FILE_EXT = frozenset("json yaml yml md py js ts txt toml sh log csv".split())
_PATH_EXT = re.compile(r"[^./]\.[A-Za-z0-9]*[A-Za-z][A-Za-z0-9]*$")
_WRAP = "`'\"()[]<>{},;:.!?*_«»“”„‘’…"  # punctuation and markdown/quote wrappers around a token
_CONF_EXT = (".yaml", ".yml", ".conf", ".kubeconfig", ".pem")


def names_identifier(line: str) -> bool:
    """True when the line holds an identifier-shaped token (see above)."""
    if _IPV4.search(line) or _URL.search(line):
        return True
    if any(m.group(1).lower() not in _FILE_EXT and sum(c.isalpha() for c in m.group(0)) > 3
           for m in _HOST.finditer(line)):
        return True
    for tok in line.split():
        tok = re.sub(r":\d+$", "", tok.strip(_WRAP)).strip(_WRAP)  # a :NN line suffix, as in path.sh:12
        low = tok.lower()
        if any(low.endswith(e) and len(low) > len(e) for e in _CONF_EXT):
            return True
        if "/" in tok and _PATH_EXT.search(tok.rsplit("/", 1)[1]):
            return True
    return False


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


# yaml's own errors, plus what it lets through: chr() on an out-of-range "\U00110000" escape, an impossible date
YAML_ERRORS = (yaml.YAMLError, ValueError, OverflowError)


def secret_error(text: str, path) -> str | None:
    """Why a note can't hold this text (it carries a credential), or None. Names the rule, never the value.
    Frontmatter scalars are searched decoded too: a YAML escape (`"\\tAKIA..."`) or a folded line hides a key."""
    m = SECRET.search(text) or _frontmatter_secret(text)
    if not m:
        return None
    return (f"{Path(path).name}: holds what looks like a secret ({m.lastgroup.replace('_', ' ')}); store a reference "
            "instead (the secret's name in the owner's keyring), never the value")


def _frontmatter_secret(text: str) -> re.Match | None:
    front = _FRONTMATTER.match(text.replace("\r\n", "\n"))
    if not front:
        return None
    try:  # tokens, not safe_load: no alias expansion, and a bad date can't raise
        for t in yaml.scan(front.group(1)):
            if isinstance(t, yaml.ScalarToken) and (m := SECRET.search(t.value)):
                return m
    except YAML_ERRORS:
        pass  # unreadable frontmatter is frontmatter_error's to refuse
    return None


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
    except YAML_ERRORS as e:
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
    """Why cogscribe can't read this note as written, or None. Stricter than parse_note: a name/description/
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
    lines = [*str(meta.get("description", "")).splitlines(), *_split_frontmatter(text, path)[1].splitlines()]
    if ("retires" not in meta and "retires" not in nested and meta.get("invalidated_by") is None
            and any(RETIREMENT.search(ln) and names_identifier(ln) for ln in lines)):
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


# --- [[link]] parsing (here, not in sweep.py: check-note's link rule must not import numpy) ---------------------

def scan_lines(text: str) -> list[tuple[int, str]]:
    """(1-based file line number, line) for the description and body lines of a note's raw text; other
    frontmatter keys (retires itself, names, dates) are skipped. Text without frontmatter: every line."""
    end = _front_end(text)
    out, desc = [], False
    for i, ln in enumerate(text.split("\n"), start=1):
        if i <= end:
            if 1 < i < end and ln and not ln[0].isspace() and not ln.startswith("-"):
                desc = ln.startswith("description:")  # a new top-level key; continuations keep the state
            if not (desc and 1 < i < end):
                continue
        out.append((i, ln))
    return out


def _front_end(text: str) -> int:
    """The file line number of the closing frontmatter ---, or 0 when the text has no frontmatter."""
    m = _FRONTMATTER.match(text)
    try:  # as core._split_frontmatter: a block that is not a YAML mapping (a --- rule) is body
        front = m and isinstance(yaml.safe_load(m.group(1)), dict)
    except YAML_ERRORS:
        front = False
    return m.group(1).count("\n") + 3 if front else 0  # opening ---, frontmatter lines, closing ---


# [[target]] / [[target|alias]]; the target resolves to a note whose file stem or frontmatter name equals it.
LINK = re.compile(r"\[\[([^\[\]|\n]+?)(?:\|[^\[\]\n]*)?\]\]")
CODE_SPAN = re.compile(r"`+[^`\n]*`+")
FENCE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?(`{3,}|~{3,})(.*)$")  # also a fence opened on a list item


def _link_target(raw: str) -> str:
    """[[note#section]] and [[note.md]] resolve to note."""
    t = raw.split("#", 1)[0].strip()
    return t[:-3] if t.lower().endswith(".md") else t


def _prose_lines(text: str):
    """scan_lines minus fenced code blocks, with inline code spans blanked (same length): [[x]] in code documents syntax."""
    # fence: the opening run; closed only by a line holding just that char, at least as long (no list marker:
    # a "- ```" inside a block is code). Opened on a list item, it also ends at the first non-blank line indented
    # less than the item's content (CommonMark ends the item there), so an unclosed one hides only its item.
    fence, item_indent = None, 0
    for i, ln in scan_lines(text):
        if fence:
            s = ln.strip()
            if s and set(s) == {fence[0]} and len(s) >= len(fence):
                fence = None
                continue
            if not (item_indent and s and len(ln) - len(ln.lstrip()) < item_indent):
                continue
            fence = None  # the list item ended; this line is prose again
        m = FENCE.match(ln)
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):  # ```x``` on one line is an inline span
            fence, item_indent = m.group(1), (m.start(1) if ln.lstrip()[0] not in "`~" else 0)
            continue
        yield i, ln, CODE_SPAN.sub(lambda m: " " * len(m.group(0)), ln)  # blanked in place: columns stay valid


def _loose(s: str) -> str:
    return re.sub(r"[-_ ]+", "-", s.strip().lower())


_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # the C loader when built: check-note reads every note


_NAME_LINE = re.compile(r"^name:[ \t]*(.*?)[ \t]*$", re.MULTILINE)
_INVALID_LINE = re.compile(r"^invalidated_by:[ \t]*(.*?)[ \t]*$", re.MULTILINE)


def note_header(text: str, path) -> tuple[str, bool]:
    """(recall name, invalidated) from the frontmatter alone, as parse_note would read them. Frontmatter YAML
    cannot load (a ': ' in a description, an impossible date) is read by line regex, so its name still resolves
    links and its invalidated_by still counts; no frontmatter: the file stem, live."""
    m = _FRONTMATTER.match(text)
    if not m:
        return Path(path).stem, False
    try:
        meta = yaml.load(m.group(1), Loader=_LOADER)
    except YAML_ERRORS:
        name, inv = _NAME_LINE.search(m.group(1)), _INVALID_LINE.search(m.group(1))
        unq = (name.group(1).strip("'\"") if name else "") or Path(path).stem
        return unq, bool(inv and inv.group(1) not in ("", "~", "null", "Null", "NULL"))
    if not isinstance(meta, dict):
        return Path(path).stem, False
    return str(meta.get("name", Path(path).stem)), meta.get("invalidated_by") is not None


def read_header(path) -> tuple[str, bool]:
    """note_header of the file at path; a stray non-UTF-8 byte is replaced (its name and invalidated_by still
    read); a file that cannot be read (a dangling symlink, a directory named *.md) counts by its stem, live, so
    one bad file never turns the link rule off for the others."""
    try:
        return note_header(Path(path).read_text(encoding="utf-8", errors="replace"), path)
    except (OSError, ValueError):
        return Path(path).stem, False


def link_index(notes) -> tuple[set[str], dict[str, dict[Path, str]], set[str]]:
    """notes: (path, name, invalidated) per note. Returns (every note's stem and name: what a link resolves to,
    invalidated notes included; loose key -> {path: stem} of the LIVE notes whose stem or name has that key;
    the stems 2+ notes share (subdirectories): a link by such a stem may resolve to the other note)."""
    exact: set[str] = set()
    loose: dict[str, dict[Path, str]] = {}
    seen: set[str] = set()
    shared: set[str] = set()
    for path, name, invalidated in notes:
        stem = Path(path).stem
        if stem in seen:
            shared.add(stem)
        seen.add(stem)
        exact |= {stem, name}
        if not invalidated:  # a note counts once even when its stem and name share a key
            for k in {_loose(stem), _loose(name)}:
                loose.setdefault(k, {})[Path(path)] = stem
    return exact, loose, shared


def near_miss(target: str, idx) -> list[str] | None:
    """None when the link target resolves (idx = link_index(...)); else the stems of the live notes it loosely
    matches (sorted): one is the note it meant; none, 2+, or one whose stem another note shares (rewriting to it
    could resolve elsewhere: returned twice) leave it for the session."""
    exact, loose, shared = idx
    if target in exact:
        return None
    stems = sorted(loose.get(_loose(target), {}).values())
    return stems * 2 if len(stems) == 1 and stems[0] in shared else stems


def link_near_misses(text: str, idx) -> list[tuple[str, str]]:
    """(target, stem) for each distinct [[link]] outside code (sweep's parser: description and body) that
    resolves to no note but loosely matches exactly one live note."""
    out = {}
    for _i, _ln, prose in _prose_lines(text):
        for m in LINK.finditer(prose):
            t = _link_target(m.group(1))
            if t and (stems := near_miss(t, idx)) and len(stems) == 1:
                out[t] = stems[0]
    return list(out.items())


# --- bare #N references (check-note and curate apply refuse new ones) ------------------------------------------
# A ticket or PR number is written t:#N, pr:#N or owner/repo#N; a bare #N is ambiguous (2026-12-15 incident).
# (A) #N on its own, not after a word char, ./&#, a letter + "-" (slug-#3; #60-#67 counts twice), t: or pr:;
# (B) a letters-only word glued to it (PR#46, ранг#3), not after a word char, ./[- (owner/repo#N, [[my-note#2]]).
BARE_REF = re.compile(r"(?<![\w./&#])(?<![^\W\d]-)(?<!(?<!\w)t:)(?<!(?<!\w)pr:)(#\d+)(?!\w)"
                      r"|(?<![\w./\[-])[^\W\d_]+(#\d+)(?!\w)")
_LONE_REF_SPAN = re.compile(r"`+\s*#\d+\s*`+")  # `#3` (padded too) stays bare: backticks must not escape the rule


def bare_refs(text: str) -> list[str]:
    """The distinct bare #N tokens in a note's description and body lines (every line of MEMORY.md), in order of
    first appearance, plus the frontmatter invalidated_by value (all its lines). Fenced code is skipped, a code span with other text and
    a [[link]] target blanked (its alias is checked); a list note's item id is exempt."""
    from cogscribe.listnote import _ITEM_ID, is_list_note  # lazy: listnote imports core

    text = text.replace("\r\n", "\n")
    end, is_list = _front_end(text), is_list_note(text)
    out: list[str] = []
    inv, on = [], False  # the invalidated_by key line and its continuation lines (yaml.safe_dump wraps at 80)
    for i, ln in enumerate(text.split("\n")[1:end - 1] if end else [], 2):
        if ln and not ln[0].isspace() and not ln.startswith("-"):  # a new top-level key
            on = ln.startswith("invalidated_by:")
        if on:
            inv.append((i, ln, ln))
    for i, ln, _ in [*inv, *_prose_lines(text)]:
        line = CODE_SPAN.sub(lambda m: m.group(0) if _LONE_REF_SPAN.fullmatch(m.group(0)) else " " * len(m.group(0)), ln)
        for m in LINK.finditer(line):  # [[Some Note#2]]: a link target, never a ref; an alias is visible text
            line = line[:m.start(1)] + " " * (m.end(1) - m.start(1)) + line[m.end(1):]
        if is_list and i > end and (m := _ITEM_ID.match(line)):
            line = " " * m.end(1) + line[m.end(1):]
        for m in BARE_REF.finditer(line):
            tok = m.group(1) or m.group(2)
            if tok not in out:
                out.append(tok)
    return out


def bare_ref_error(text: str, path, before: str | None = None) -> str | None:
    """Why a note can't hold this text (a bare #N it did not hold before, `before` = the text on disk), or None."""
    old = set(bare_refs(before)) if before else set()
    new = [t for t in bare_refs(text) if t not in old]
    if not new:
        return None
    more = ", …" if len(new) > 5 else ""
    return (f"{Path(path).name}: bare #N reference(s) {', '.join(new[:5])}{more}; write t:#N for a ticket, pr:#N for "
            "this repository's PR, owner/repo#N elsewhere; if the source does not say which, drop the number and "
            "name the change by its subject")
