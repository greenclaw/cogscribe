"""Word overlap between each task's prompt and the notes it needs: `python bench/value/overlap.py`.

Content words, lower case, crude plural and verb endings cut. "head" is what the index and engram's hook show (index line,
name, description), "note" the whole text. A task counts as sharing no word when its head column is empty."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
STOP = set("a an and any are as at be been but by can do does each every first for from has have if in into is it its last let like "
           "line lines make must name names no not of on one only or other over path per read root run same so src than that the "
           "their them then there this to two up use uses using when where which with write you your add file files value".split())


def words(text):
    found = set()
    for w in re.findall(r"[a-z]{3,}", text.lower()):
        w = re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w
        if w not in STOP:
            found.add(w)
    return found


def rows():
    stores = json.loads((HERE / "stores" / "stores.json").read_text())
    for task, slugs in stores["needed"].items():
        prompt = words(json.loads((HERE / "tasks" / task / "task.json").read_text())["prompt"])
        notes = {s: (HERE / "stores" / "notes" / f"{s}.md").read_text() for s in slugs}
        head = " ".join(stores["index"][s] + " ".join(re.findall(r"^(?:name|description):(.*)$", t, re.M)) for s, t in notes.items())
        yield task, sorted(prompt & words(head)), sorted(prompt & words(" ".join(notes.values())))


if __name__ == "__main__":
    none = 0
    for task, head, note in rows():
        none += not head
        print(f"{task}: head {', '.join(head) or '-'} | note {len(note)}: {', '.join(note)}")
    print(f"{none} tasks share no word with the head of their notes")
