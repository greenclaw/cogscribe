"""What `cogscribe hook` prints on a store whose MEMORY.md is longer than Claude Code loads.

400 made-up notes (tests/fixtures/precision_store.json plus generated distractors) and 60 prompts: 20 about a note the
loaded index already names, 20 about a note beyond the cut, 20 about nothing in the store. Runs the shipped entrypoint
(`main(["hook", ...])`) with the index loaded and with built-in memory off, next to the previous rule (the 3 best
notes over a cosine of 0.35).

  uv run python bench_precision.py [-v]
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from cogscribe import relevance
from cogscribe.cli import _store_candidates, main
from cogscribe.store import build_index, recall

FIXTURE = Path(__file__).parent / "tests" / "fixtures" / "precision_store.json"
NOTES = 400
MODES = {"hook": "0", "hook, built-in memory off": "1", "previous rule": "0"}  # CLAUDE_CODE_DISABLE_AUTO_MEMORY
_THINGS = ("cargo hoist", "ticket archive", "paint store", "bilge pump", "staff canteen", "anchor winch", "car ramp",
           "uniform order", "harbour lease", "bow thruster", "first aid kit", "lifejacket locker", "chart table",
           "ballast tank", "newsletter", "training room", "parking lot", "gift shop", "ice machine", "flag set",
           "generator two", "visitor badge", "window cleaning", "coffee supplier", "lost property", "mooring line",
           "fire drill", "crew roster", "brochure print", "waste contract", "workshop bench", "paper archive",
           "travel agency desk", "engine spare part", "sunday schedule", "deck chair")
_FACTS = (("owner", "{t}: the contact person is the shift lead", "Ask in the morning, the afternoon shift does not know it."),
          ("check", "{t}: inspected every second month", "The list hangs on the office wall."),
          ("supplier", "{t}: ordered from the usual supplier in town", "Delivery takes a week."),
          ("budget", "{t}: paid from the maintenance budget", "Anything above the limit needs a second signature."),
          ("colour", "{t}: marked with a grey sticker", "Older ones still have a white one."),
          ("place", "{t}: kept in the east building", "The door is locked after six."),
          ("history", "{t}: replaced two years ago", "The old one was sold."),
          ("manual", "{t}: the manual is in the blue folder", "There is no digital copy."),
          ("plan", "{t}: nothing planned before autumn", "The topic comes back in the September meeting."),
          ("rule", "{t}: two people sign the form", "One of them must be on duty."))


def build(mem: Path, data: dict) -> dict[str, list[dict]]:
    """Write the store: the visible notes spread over the index's first half, the hidden ones over its last part."""
    spare = [{"name": f"{t.replace(' ', '-')}-{n}", "type": "reference", "description": d.format(t=t.capitalize()), "body": b}
             for n, d, b in _FACTS for t in _THINGS][:NOTES - len(data["visible"]) - len(data["hidden"])]
    order, vis, hid = [], list(data["visible"]), list(data["hidden"])
    for i in range(NOTES):
        src = vis if i % 9 == 4 and vis else hid if i >= 205 and i % 9 == 4 and hid else spare
        order.append((src or spare or vis or hid).pop(0))
    mem.mkdir(parents=True, exist_ok=True)
    for n in order:
        (mem / f"{n['name']}.md").write_text(f"---\nname: {n['name']}\ndescription: {json.dumps(n['description'], ensure_ascii=False)}\n"
                                             f"type: {n['type']}\n---\n{n['body']}\n", encoding="utf-8")
    (mem / "MEMORY.md").write_text("# Memory\n\n" + "".join(f"- [{n['name']}]({n['name']}.md) — {n['description']}\n" for n in order),
                                   encoding="utf-8")
    loaded = relevance.loaded_part((mem / "MEMORY.md").read_text(encoding="utf-8"))
    for kind, want in (("visible", True), ("hidden", False)):  # the fixture must be what it says
        assert all((f"({n['name']}.md)" in loaded) is want for n in data[kind]), kind
    return {"visible": data["visible"], "hidden": data["hidden"], "nothing": [{"name": None, "prompt": p} for p in data["nothing"]]}


def hook(prompt: str) -> list[str]:
    """Names of the notes the hook prints, in order."""
    out, stdin = io.StringIO(), sys.stdin
    sys.stdin = io.StringIO(json.dumps({"prompt": prompt}))
    try:
        with contextlib.redirect_stdout(out):
            main(["hook"])  # as Claude Code runs it: the store comes from the start directory
    finally:
        sys.stdin = stdin
    if "cogscribe: " in out.getvalue():  # an OFF or "still building" line: the numbers would be worthless
        raise SystemExit(out.getvalue())
    return re.findall(r"^- \[(?!rejected\])[^\]]*\] (\S+) — ", out.getvalue(), re.M)


def run(verbose: bool = False, modes=tuple(MODES)) -> dict:
    data, res = json.loads(FIXTURE.read_text(encoding="utf-8")), {}
    with tempfile.TemporaryDirectory() as d:
        old = dict(os.environ)
        os.environ |= {"CLAUDE_CONFIG_DIR": d, "CLAUDE_PROJECT_DIR": d}  # not this machine's settings
        for k in ("CLAUDE_CODE_PROJECT_DIR_NAME", "CLAUDE_CODE_DISABLE_CLAUDE_MDS", "COGSCRIBE_RELEVANCE_FLOOR", "COGSCRIBE_DISABLE"):
            os.environ.pop(k, None)
        try:
            mem = _store_candidates(d)[0]
            kinds = build(mem, data)
            build_index(mem)
            for mode in modes:
                os.environ["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = MODES[mode]
                for kind, items in kinds.items():
                    found = [hook(n["prompt"]) if mode != "previous rule" else
                             [h.name for h in recall(mem, n["prompt"], k=3, floor=0.35)] for n in items]
                    hit = [n["name"] in f if n["name"] else not f for n, f in zip(items, found)]
                    res[mode, kind] = (sum(hit), len(items), sum(map(len, found)) / len(items))
                    if verbose and mode == "hook":
                        for n, f, ok in zip(items, found, hit):
                            print(f"  {kind:8s} {'ok  ' if ok else 'miss'} {n['prompt'][:70]} -> {f}")
        finally:
            os.environ.clear()
            os.environ.update(old)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-v", action="store_true", help="print every prompt with the notes the hook printed")
    for (mode, kind), (ok, n, lines) in run(ap.parse_args().v).items():
        what = "silent" if kind == "nothing" else "its note printed"
        print(f"{mode:26s} {kind:8s} {what} {ok}/{n}, {lines:.2f} lines per prompt")
