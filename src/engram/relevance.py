"""Which recalled notes `engram hook` prints.

Claude Code puts the top of the store's MEMORY.md into every session. A note linked there is already visible, so
repeating its index line only costs context: it prints on a strong match alone. A note beyond the cut (or never
indexed, or a session without built-in memory) is hidden: recall is the only way to it, so a lenient gate applies.
All numbers were fitted in PREC-1 (2026-12-20; results in the task directory, untracked: real prompts and stores).
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

import numpy as np

from engram import embed
from engram.core import _FRONTMATTER, INDEX_FILE

MAX_VISIBLE = 2  # lines for notes the session already sees in the index; the hook's -k caps both kinds together
# What Claude Code 2.1.353 loads of MEMORY.md, read from its requests (the docs say "200 lines or 25KB"): frontmatter
# and block comments removed, then 200 lines, then whole lines up to 25,000 UTF-16 units.
LOADED_LINES, LOADED_CHARS = 200, 25_000
MANAGED = Path("/Library/Application Support/ClaudeCode" if sys.platform == "darwin" else "/etc/claude-code")
_COMMENT = re.compile(r"^[ \t]*<!--.*?-->[ \t]*\n?", re.S | re.M)


@dataclass(frozen=True)
class Calibration:
    """Per embedder: cosines of two models are not comparable."""

    weights: tuple[float, float, float, float]  # bias, cosine in deviations from the neutral texts, identifiers, words
    strict: float  # visible notes: silent on 80% of the fitted prompts that no note helps
    hidden: float  # hidden notes: raw cosine; the highest gate that keeps the bench sets' expected notes


CALIBRATION = {
    "fp32": Calibration((-5.449, 0.4425, 0.9737, 0.5258), -1.890, 0.424),
    "int8": Calibration((-5.4617, 0.4546, 0.9634, 0.5265), -1.931, 0.437),
}


def calibration() -> tuple[str, Calibration] | None:
    """The active embedder's name and numbers; None for a model nobody calibrated (ENGRAM_EMBED_REPO)."""
    active = getattr(embed, "active", None)  # SETUP-1 names the model; before it only the repo variable chooses
    name = active().name if active else "fp32" if os.environ.get("ENGRAM_EMBED_REPO", "BAAI/bge-m3") == "BAAI/bge-m3" else ""
    return (name, CALIBRATION[name]) if name in CALIBRATION else None


def loaded_part(text: str) -> str:
    """The part of a MEMORY.md that Claude Code puts into a session."""
    if m := _FRONTMATTER.match(text):
        text = m.group(2)
    out, size = [], 0
    for ln in _COMMENT.sub("", text).strip().split("\n")[:LOADED_LINES]:
        size += len(ln.encode("utf-16-le", "surrogatepass")) // 2 + bool(out)
        if size > LOADED_CHARS:
            return "\n".join(out) if out else ln[:LOADED_CHARS]  # only a first line that is too long is cut inside
        out.append(ln)
    return "\n".join(out)


def _flag(name: str) -> bool | None:
    v = os.environ.get(name, "").strip().lower()
    return None if not v else v not in ("0", "false", "no", "off")


def index_loaded(start: Path, root: Path, config: Path) -> bool:
    """Does Claude Code load MEMORY.md in a session started in `start` (main repository `root`, config dir
    `config`)? The environment wins over the settings files, and those in Claude Code's order; on is the default.
    ponytail: --settings on the command line and server-managed settings are not visible to a hook."""
    if _flag("CLAUDE_CODE_DISABLE_CLAUDE_MDS"):
        return False
    if (off := _flag("CLAUDE_CODE_DISABLE_AUTO_MEMORY")) is not None:
        return not off
    files = [*sorted((MANAGED / "managed-settings.d").glob("*.json"), reverse=True), MANAGED / "managed-settings.json",
             root / ".claude/settings.local.json", start / ".claude/settings.local.json",
             start / ".claude/settings.json", config / "settings.json"]
    for f in files:
        try:
            v = json.loads(f.read_text(encoding="utf-8")).get("autoMemoryEnabled")
        except (OSError, ValueError, AttributeError):  # absent, unreadable or no object: Claude Code skips it too
            continue
        if isinstance(v, bool):
            return v
    return True


def visible_files(mem_dir: Path) -> set[tuple[int, int]]:
    """(device, inode) of every file linked by a line of the loaded index part."""
    from engram.sweep import INDEX_LINK

    try:
        text = (Path(mem_dir) / INDEX_FILE).read_text(encoding="utf-8", errors="replace")
    except OSError:  # no index: every note is hidden
        return set()
    out = set()
    for a, b in INDEX_LINK.findall(loaded_part(text)):
        try:
            st = os.stat(Path(mem_dir) / unquote(a or b))
        except (OSError, ValueError):  # a missing target, a URL, an embedded NUL
            continue
        out.add((st.st_dev, st.st_ino))
    return out


_AGENT = re.compile(r"^\[agent-deck from:[^\]]*\]\s*")  # a sender tag, not the request's words
_TOKEN = re.compile(r"\w[\w./:#@-]*\w|\w")


def _tokens(text: str) -> tuple[set[str], set[str]]:
    """(identifiers, words): a path, file name, flag, version or CamelCase token; and every word of 4+ letters."""
    ids, words = set(), set()
    for w in _TOKEN.findall(text):
        low = w.lower()
        if len(low) < 3:
            continue
        if (re.search(r"\d|[_./:@-]", w) and re.search(r"[^\W\d]", w)) or re.search(r"[a-z][A-Z]", w) or (
                w.isupper() and len(w) > 3):
            ids.add(low)
        if "/" in w:
            ids.update(x.lower() for x in w.split("/") if len(x) > 3 and re.search(r"[._-]", x))
        words.update(p for p in re.split(r"[\W_]+", low) if len(p) > 3 and not p.isdigit())
    return ids, words


def overlap(prompt: str, notes: list[str]) -> np.ndarray:
    """Per note: identifiers shared with the prompt (3 at most) and shared words weighted by rarity. Only what at most
    a fifth of the store's notes hold counts.
    ponytail: tokenizes every note per prompt (10 ms for 56 notes); keep the tokens in the index when a store outgrows it."""
    pid, pw = _tokens(_AGENT.sub("", prompt))
    toks = [_tokens(t) for t in notes]
    n, df = len(toks), Counter(w for ids, ws in toks for w in ids | ws)
    rare = {w for w in pid | pw if 0 < df[w] <= max(1, 0.2 * n)}
    return np.array([(min(3, len(pid & ids & rare)),
                      sum(math.log((n + 1) / (df[w] + 0.5)) for w in sorted(pw & ws & rare)) / math.sqrt(max(4, len(pw))))
                     for ids, ws in toks], dtype=float).reshape(-1, 2)


def _neutral(name: str) -> np.ndarray:
    """Vectors of 50 texts about nothing in particular (tests/fixtures/neutral_texts.json), embedded by that model."""
    with np.load(Path(__file__).with_name("neutral.npz")) as z:
        return z[name].astype(np.float32)


def _file_id(path) -> tuple[int, int] | None:
    try:
        st = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    return st.st_dev, st.st_ino


def _text(path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def select(mem_dir, prompt: str, found, k: int, loaded: bool = True):
    """The hits to print, from `store.recall`'s full ranking (k=None, floor=-1): hidden notes first, then at most
    MAX_VISIBLE strong matches among the visible ones, k in all. Returns the same kind of list as `found`.
    The cosine is a gate, never the order: ranked by cosine alone, the first 3 held only 40 of the bench sets' 44
    expected notes, ranked as recall does (importance, recency) all 44."""
    from engram.store import _env_floor

    cal, q = calibration(), getattr(found, "query", None)
    if q is None or not found:  # nothing was searched (or a plain list)
        return found.only(found[:k]) if hasattr(found, "only") else found[:k]
    if cal is None:  # an uncalibrated model: the plain floor
        tau = _env_floor()
        return found.only([h for h in found if h.relevance >= tau][:k])
    name, c = cal
    floor = _env_floor() if os.environ.get("ENGRAM_RELEVANCE_FLOOR") else None  # an explicit one wins over `hidden`
    gate = c.hidden if floor is None else floor  # and is a minimum for visible notes, on top of `strict`
    seen = visible_files(mem_dir) if loaded else set()
    there = [(h, s) for h in found if (s := _file_id(h.path))]  # a note deleted since the search is no hit
    found, is_seen = found.only([h for h, _ in there]), [s in seen for _, s in there]
    out = [h for h, s in zip(found, is_seen) if not s and h.relevance >= gate][:k]
    if any(is_seen) and len(out) < k:
        neutral = _neutral(name) @ q
        z = (np.array([h.relevance for h in found]) - neutral.mean()) / neutral.std()
        o = overlap(prompt, [_text(h.path) for h in found])
        s = c.weights[0] + c.weights[1] * z + o @ np.array(c.weights[2:])
        strong = [i for i in np.argsort(-s, kind="stable") if is_seen[i] and s[i] >= c.strict
                  and (floor is None or found[i].relevance >= floor)]
        out += [found[i] for i in strong[:min(MAX_VISIBLE, k - len(out))]]
    return found.only(out)
