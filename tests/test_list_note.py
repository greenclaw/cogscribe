"""List notes (`list: true`): `engram check-note` refuses list-hygiene violations, and `engram hook` names a
list note's overdue items on its recall hit line. Ordinary notes behave as before."""
import io
import json
from datetime import date, timedelta

import pytest
from test_note_guard import _check, _store_path

from engram import listnote
from engram.cli import main
from engram.store import Hit

PAST = (date.today() - timedelta(days=3)).isoformat()
FUTURE = (date.today() + timedelta(days=30)).isoformat()

HEAD = "---\nname: post-release\ndescription: open checks to run after a release\ntype: project\nlist: true\n---\n"
NESTED_HEAD = ("---\nname: post-release\ndescription: open checks to run after a release\n"
               "metadata:\n  type: project\n  list: true\n---\n")
INTRO = "Shared checklist. Delete an item once it is done.\n\n"
GOOD_BODY = (INTRO + f"- smoke-api: run the API smoke after the next release due: {FUTURE}\n"
             f"  continuation with run after the release is done\n"
             f"- #42: recheck the import timing, due: {PAST} (after the next release)\n")
GOOD = HEAD + GOOD_BODY


def _w(tmp_path, content, name="x.md"):
    return {"tool_name": "Write", "tool_input": {"file_path": str(_store_path(tmp_path, name)), "content": content}}


def _edit(note, old, new):
    return {"tool_name": "Edit", "tool_input": {"file_path": str(note), "old_string": old, "new_string": new}}


def test_good_list_note_passes(tmp_path, monkeypatch, capsys):
    assert _check(monkeypatch, capsys, _w(tmp_path, GOOD)) == (0, "", "")
    assert _check(monkeypatch, capsys, _w(tmp_path, NESTED_HEAD + GOOD_BODY)) == (0, "", "")


BAD = {
    "done-word": (f"- smoke-api: run it DONE due: {FUTURE}\n", "smoke-api", "delete the item"),
    "done-ru": (f"- smoke-api: прогнать ГОТОВО due: {FUTURE}\n", "smoke-api", "delete the item"),
    "done-check": (f"- smoke-api: run it ✅ due: {FUTURE}\n", "smoke-api", "delete the item"),
    "done-box": (f"- smoke-api: [x] run it due: {FUTURE}\n", "smoke-api", "delete the item"),
    "done-strike": (f"- smoke-api: ~~run it~~ due: {FUTURE}\n", "smoke-api", "delete the item"),
    "done-continuation": (f"- smoke-api: run it due: {FUTURE}\n  CLOSED on monday\n", "smoke-api", "delete the item"),
    "no-id": (f"- run the smoke due: {FUTURE}\n", "line", "id"),
    "digit-id": (f"- 3: run the smoke due: {FUTURE}\n", "3", "digits"),
    "dup-id": (f"- smoke: a due: {FUTURE}\n- Smoke: b due: {FUTURE}\n", "smoke", "also"),
    "no-due": ("- smoke-api: run it after the next release\n", "smoke-api", "due: YYYY-MM-DD"),
    "bad-date": ("- smoke-api: run it due: 2026-13-01\n", "smoke-api", "valid"),
    "junk-date": ("- smoke-api: run it due: 2026-12-01xyz\n", "smoke-api", "due: YYYY-MM-DD"),
}


@pytest.mark.parametrize("head", [HEAD, NESTED_HEAD], ids=["top", "nested"])
@pytest.mark.parametrize("case", BAD)
def test_write_of_a_violating_list_note_is_refused(tmp_path, monkeypatch, capsys, case, head):
    body, who, fix = BAD[case]
    rc, out, err = _check(monkeypatch, capsys, _w(tmp_path, head + INTRO + body))
    assert rc == 2, err
    assert "x.md" in err and who in err and fix in err


@pytest.mark.parametrize("case", BAD)
def test_same_body_without_the_flag_passes(tmp_path, monkeypatch, capsys, case):
    content = HEAD.replace("list: true\n", "") + INTRO + BAD[case][0]
    assert _check(monkeypatch, capsys, _w(tmp_path, content)) == (0, "", "")


def test_every_violation_is_listed_one_line_each(tmp_path, monkeypatch, capsys):
    body = f"- a: x DONE due: {FUTURE}\n- a: y\n- z due: {FUTURE}\n"
    rc, _, err = _check(monkeypatch, capsys, _w(tmp_path, HEAD + body))
    assert rc == 2
    lines = err.strip().splitlines()
    assert len(lines) == 1 + 4  # header + done, dup, no due, no id


def test_edit_adding_done_to_a_good_list_note_is_refused(tmp_path, monkeypatch, capsys):
    note = _store_path(tmp_path)
    note.write_text(GOOD)
    rc, _, err = _check(monkeypatch, capsys, _edit(note, "run the API smoke", "run the API smoke DONE"))
    assert rc == 2 and "smoke-api" in err and "delete the item" in err


@pytest.mark.parametrize("old,new", [("- smoke-api:", "- smoke-api"),          # no id
                                     ("- #42:", "- smoke-api:"),               # duplicate
                                     (f"due: {FUTURE}", "after the release")])  # no due
def test_edit_breaking_items_is_refused(tmp_path, monkeypatch, capsys, old, new):
    note = _store_path(tmp_path)
    note.write_text(GOOD)
    assert _check(monkeypatch, capsys, _edit(note, old, new))[0] == 2


def test_edit_making_the_description_enumerate_items_is_refused(tmp_path, monkeypatch, capsys):
    note = _store_path(tmp_path)
    note.write_text(GOOD)
    rc, _, err = _check(monkeypatch, capsys, _edit(note, "description: open checks to run after a release",
                                                   'description: "smoke-api and #42"'))
    assert rc == 2 and "description names items" in err and "frontmatter" not in err


def test_edit_of_a_list_note_with_old_violations_is_refused_until_fixed(tmp_path, monkeypatch, capsys):
    note = _store_path(tmp_path)
    note.write_text(GOOD + "- old: closed DONE due: 2026-01-01\n")
    assert _check(monkeypatch, capsys, _edit(note, "import timing", "import time"))[0] == 2
    assert _check(monkeypatch, capsys, _edit(note, "- old: closed DONE due: 2026-01-01\n", "")) == (0, "", "")


def test_lowercase_done_prose_passes(tmp_path, monkeypatch, capsys):
    content = HEAD + f"- deploy: run once the migration is done and fixed due: {FUTURE}\n"
    assert _check(monkeypatch, capsys, _w(tmp_path, content)) == (0, "", "")


def test_description_with_one_common_word_id_passes_and_two_ids_refused(tmp_path, monkeypatch, capsys):
    body = f"- smoke: run the smoke due: {FUTURE}\n- deploy-check: check the deploy due: {FUTURE}\n"
    one = HEAD.replace("open checks to run after a release", "a smoke of open checks after a release")
    assert _check(monkeypatch, capsys, _w(tmp_path, one + body)) == (0, "", "")
    two = HEAD.replace("open checks to run after a release", "covers Smoke and deploy-check.")
    rc, _, err = _check(monkeypatch, capsys, _w(tmp_path, two + body))
    assert rc == 2 and "description" in err and "what the list is for" in err
    nested = NESTED_HEAD.replace("open checks to run after a release", "covers smoke and deploy-check")
    assert _check(monkeypatch, capsys, _w(tmp_path, nested + body))[0] == 2


@pytest.mark.parametrize("head", [HEAD, NESTED_HEAD], ids=["top", "nested"])
def test_removing_the_flag_is_refused_on_write_and_edit(tmp_path, monkeypatch, capsys, head):
    note = _store_path(tmp_path)
    note.write_text(head + GOOD_BODY)
    flag = "list: true\n" if head is HEAD else "  list: true\n"
    rc, _, err = _check(monkeypatch, capsys, _w(tmp_path, (head + GOOD_BODY).replace(flag, "")))
    assert rc == 2 and "cannot be removed" in err
    rc, _, err = _check(monkeypatch, capsys, _edit(note, flag, ""))
    assert rc == 2 and "cannot be removed" in err


def test_write_over_an_unreadable_old_note_is_judged_on_new_text_only(tmp_path, monkeypatch, capsys):
    note = _store_path(tmp_path)
    note.write_text("---\nname: x\ndescription: a: b: [\n---\nb\n")  # old YAML is broken
    plain = HEAD.replace("list: true\n", "") + "body\n"
    assert _check(monkeypatch, capsys, _w(tmp_path, plain)) == (0, "", "")


def test_an_exception_inside_listnote_is_a_visible_pass(tmp_path, monkeypatch, capsys):
    def boom(*a, **k):
        raise RuntimeError("bad\nthing")
    monkeypatch.setattr(listnote, "violations", boom)
    rc, out, err = _check(monkeypatch, capsys, _w(tmp_path, HEAD + "- x DONE\n"))
    assert rc == 0 and out == ""
    assert err == "engram check-note: internal error, not checked: RuntimeError: bad thing\n"


def test_kill_switch_silences_list_rules(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ENGRAM_DISABLE", "1")
    assert _check(monkeypatch, capsys, _w(tmp_path, HEAD + "- x DONE\n")) == (0, "", "")


# --- recall hook: overdue items on a list note's hit line ------------------------------------------

def _hook(monkeypatch, capsys, mem, hits):
    monkeypatch.setattr("engram.store.recall", lambda *a, **k: hits)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "what checks are open after the release?"})))
    rc = main(["hook", "--dir", str(mem)])
    return rc, capsys.readouterr().out.splitlines()


def _hit(path, name="post-release"):
    return Hit(name=name, description="open checks to run after a release", type="project", path=str(path),
               score=1.0, relevance=0.9)


@pytest.mark.parametrize("head", [HEAD, NESTED_HEAD], ids=["top", "nested"])
def test_hook_names_only_past_due_items_of_a_list_note(tmp_path, monkeypatch, capsys, head):
    mem = tmp_path / "memory"
    mem.mkdir()
    (mem / "list.md").write_text(head + GOOD_BODY)
    (mem / "plain.md").write_text(HEAD.replace("list: true\n", "") + GOOD_BODY)
    rc, lines = _hook(monkeypatch, capsys, mem, [_hit(mem / "list.md"), _hit(mem / "plain.md", "plain")])
    assert rc == 0
    assert lines[1] == f"- [project] post-release — open checks to run after a release ({mem / 'list.md'}) — overdue: #42"
    assert lines[2] == f"- [project] plain — open checks to run after a release ({mem / 'plain.md'})"


def test_hook_caps_overdue_ids_at_five(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "memory"
    mem.mkdir()
    body = "".join(f"- item{i}: x due: {PAST}\n" for i in range(7))
    (mem / "list.md").write_text(HEAD + body)
    _, lines = _hook(monkeypatch, capsys, mem, [_hit(mem / "list.md")])
    assert lines[1].endswith(" — overdue: item0, item1, item2, item3, item4 +2 more")


def test_hook_line_is_unchanged_when_the_list_note_cannot_be_read(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "memory"
    mem.mkdir()
    _, lines = _hook(monkeypatch, capsys, mem, [_hit(mem / "gone.md")])
    assert lines[1] == f"- [project] post-release — open checks to run after a release ({mem / 'gone.md'})"


def test_overdue_skips_items_without_a_valid_date():
    text = HEAD + f"- a: x due: {PAST}\n- b: no date\n- c: due: 2026-13-01\n- d: due: {FUTURE}\n  - e: due: {PAST}\n"
    assert listnote.overdue_ids(text, date.today()) == ["a"]
