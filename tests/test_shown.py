"""The recall hook stays silent on automatic notices and never repeats a line the session still has in context."""
import io
import json
import os
import time
from types import SimpleNamespace

import pytest

from cogscribe import rejections, shown, store
from cogscribe.cli import main
from cogscribe.embed import model_available

ASK = "how is the application deployed to production?"
PASTE = '<pasted_content id="a1b2">\n'


class Session:
    """A fixture store and transcript; `ask` runs the hook and records its output as Claude Code does."""

    def __init__(self, tmp_path, monkeypatch, capsys, sid="s-1"):
        self.mem, self.sid, self.mp, self.capsys = tmp_path / "m", sid, monkeypatch, capsys
        self.mem.mkdir(exist_ok=True)
        self.path, self.n, self.leaf = tmp_path / f"{sid}.jsonl", 0, None

    def add(self, parent="leaf", **r):
        self.n += 1
        uuid = f"{self.sid}-{self.n}"
        r = {"parentUuid": self.leaf if parent == "leaf" else parent, "isSidechain": False, **r, "uuid": uuid}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.leaf = uuid
        return uuid

    def hook(self, prompt=ASK, **payload):
        payload = {"prompt": prompt, "session_id": self.sid, "transcript_path": str(self.path), **payload}
        self.mp.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
        assert main(["hook", "--dir", str(self.mem)]) == 0
        return self.capsys.readouterr().out

    def prompt(self, out, parent="leaf"):
        self.add(parent, type="user", message={"role": "user", "content": ASK})
        if out:
            self.add(type="attachment", attachment={"type": "hook_success", "hookEvent": "UserPromptSubmit",
                                                    "content": out.strip(), "stdout": out})

    def answer(self):
        return self.add(type="assistant", message={"role": "assistant", "content": [{"type": "text", "text": "ok"}]})

    def ask(self, parent="leaf"):
        out = self.hook()
        self.prompt(out, parent)
        self.answer()
        return out

    def compact(self):
        self.add(None, type="system", subtype="compact_boundary", logicalParentUuid=self.leaf)
        self.add(type="user", isCompactSummary=True, message={"role": "user", "content": "summary"})

    @property
    def state(self):
        return self.mem / ".cogscribe/shown" / f"{self.sid}.json"


@pytest.fixture
def notes(monkeypatch):
    """What recall finds, without a model; a test changes it in place."""
    found = [SimpleNamespace(type="project", name="hosting", description="Runs on Coolify.", path="/m/hosting.md"),
             SimpleNamespace(type="project", name="deploy", description="Deploys on push.", path="/m/deploy.md")]
    rejected = ["- [rejected] hosting: do not propose Vercel (/m/hosting.md)"]
    monkeypatch.setattr(store, "recall", lambda *a, **k: list(found))
    monkeypatch.setattr(rejections, "surface", lambda f: list(rejected))
    return found


@pytest.fixture
def s(tmp_path, monkeypatch, capsys, notes):
    return Session(tmp_path, monkeypatch, capsys)


def test_the_same_lines_print_once_and_again_after_a_compaction(s):
    first = s.ask()
    assert first.count("\n- [") == 3
    assert s.ask() == ""  # no header either
    assert s.ask() == ""
    s.compact()
    assert s.ask() == first
    assert s.ask() == ""


def test_an_answer_between_compaction_and_prompt_keeps_the_reset(s):
    first = s.ask()
    s.compact()
    s.answer()  # an automatic compaction in the middle of a turn
    assert s.ask() == first


def test_only_new_or_changed_lines_print(s, notes):
    s.ask()
    notes[0].description = "Runs on Hetzner."
    out = s.ask()
    assert "Runs on Hetzner." in out and "deploy" not in out and "[rejected]" not in out
    assert out.startswith("cogscribe semantic recall (")


def test_a_cancelled_prompt_gets_its_lines_again(s):
    before = s.answer()
    first = s.hook()
    s.prompt(first)  # cancelled: no assistant record follows it
    assert s.hook() == first
    s.prompt(first, parent=before)  # sent again from the point before it
    s.answer()
    assert s.ask() == ""


def test_an_answer_of_another_branch_does_not_confirm_a_cancelled_print(s):
    before = s.answer()
    first = s.hook()
    s.prompt(first)
    s.add(before, type="user", message={"role": "user", "content": "short"})
    s.answer()
    assert s.hook() == first


def test_a_rewind_past_an_answered_prompt_resets_once_it_is_on_disk(s):
    root = s.answer()
    first = s.ask()
    assert s.ask() == ""
    s.add(root, type="user", message={"role": "user", "content": "another way"})
    s.answer()
    assert s.ask() == first


def test_a_damaged_record_resets_once(s):
    first = s.ask()
    for bad in ('{"parentUuid":"s-1-3","isSidechain":false,"type":"assistant","uuid":"bad",\n', '{"parentUuid":[],\n'):
        with open(s.path, "a") as f:
            f.write(bad)
        s.leaf = "bad"
        assert s.ask() in ("", first)
        s.ask()
        assert s.ask() == ""


def test_sidechain_records_are_not_the_conversation(s):
    s.ask()
    leaf = s.leaf
    s.add(None, isSidechain=True, type="assistant", message={"role": "assistant", "content": []})
    s.leaf = leaf
    assert s.ask() == ""


def test_lines_that_never_reached_the_transcript_print_again(s):
    first = s.hook()
    s.answer()  # the hook was cancelled: its output is not there
    assert s.hook() == first


@pytest.mark.parametrize("text", ["{", "[]", '{"offset": "x"}', '{"offset": 0, "head": null, "lines": 3}', "\x00"])
def test_a_corrupt_state_prints_everything_and_recovers(s, text):
    first = s.ask()
    s.ask()
    s.state.write_text(text)
    assert s.ask() == first
    assert s.ask() == ""


def test_an_unwritable_state_prints_everything(s):
    (s.mem / ".cogscribe").mkdir()
    (s.mem / ".cogscribe/shown").write_text("a file where the directory belongs")
    first = s.ask()
    assert first.count("\n- [") == 3 and s.ask() == first


def test_an_unreadable_transcript_prints_everything(s):
    first = s.ask()
    s.path.unlink()
    s.path.mkdir()
    assert s.hook() == first


def test_a_transcript_that_shrank_resets(s):
    first = s.ask()
    s.ask()
    s.path.write_text("")
    s.leaf = None
    assert s.ask() == first
    assert s.ask() == ""


def test_a_transcript_that_shrank_to_an_answered_print_resets(s):
    first = s.ask()
    short, leaf = s.path.read_text(), s.leaf
    s.answer()
    s.hook()
    s.path.write_text(short)
    s.leaf = leaf
    assert s.ask() == first
    assert s.ask() == ""


def test_a_state_that_cannot_be_saved_leaves_the_older_one_valid(s, monkeypatch):
    def full(*a):
        raise OSError(28, "No space left on device")

    first = s.ask()
    assert s.ask() == ""
    monkeypatch.setattr(shown.os, "replace", full)
    assert s.ask() == ""  # held back: the transcript still shows these lines in context
    s.compact()
    assert s.ask() == first


def test_two_sessions_do_not_affect_each_other(s, tmp_path, monkeypatch, capsys):
    other = Session(tmp_path, monkeypatch, capsys, "s-2")
    first = s.ask()
    assert other.ask() == first
    assert s.ask() == other.ask() == ""


@pytest.mark.parametrize("sid", [None, 7, "", "../escape", "a/b", "..", "x" * 300])
def test_no_usable_session_id_keeps_no_state(s, sid):
    assert s.hook(session_id=sid) == s.hook(session_id=sid) != ""
    assert not (s.mem / ".cogscribe/shown").exists()


def test_old_state_files_go_on_write(s):
    s.ask()
    old, fresh = s.state.with_name("old.json"), s.state.with_name("fresh.json")
    old.write_text("{}")
    fresh.write_text("{}")
    os.utime(old, (time.time() - 8 * 86400,) * 2)
    s.ask()
    assert fresh.exists() and s.state.exists() and not old.exists()


def test_the_first_scan_reads_only_the_tail(s, monkeypatch):
    monkeypatch.setattr(shown, "READ_CAP", 2000)
    first = s.ask()
    for _ in range(50):
        s.answer()
    s.state.unlink()
    s.hook()
    assert json.loads(s.state.read_text())["lines"] == []  # a full read would find the answered print at the top
    assert s.ask() == first
    assert s.ask() == ""


def test_a_half_written_last_record_is_read_next_time(s):
    s.ask()
    with open(s.path, "a") as f:
        f.write('{"parentUuid":"s-1-3","uu')
    s.hook()
    with open(s.path, "a") as f:
        f.write('id":"late","type":"system"}\n')
    s.leaf = "late"
    assert s.ask() == ""


def test_off_lines_are_never_suppressed(s, monkeypatch):
    def boom(found):
        raise RuntimeError("injected")

    s.ask()
    monkeypatch.setattr(rejections, "surface", boom)
    off = "cogscribe: rejection recall is OFF - RuntimeError: injected\n"
    assert s.ask() == off
    assert s.ask() == off


@pytest.mark.parametrize("wrap", ["", PASTE, "  \n" + PASTE + "  "])
@pytest.mark.parametrize("prefix", shown.NOTICES)
def test_a_notice_gets_no_recall_but_keeps_the_off_lines(s, monkeypatch, prefix, wrap):
    monkeypatch.setattr(store, "recall", lambda *a, **k: pytest.fail("recall ran"))
    (s.mem / ".cogscribe").mkdir()
    (s.mem / ".cogscribe/auto-error").write_text("boom")
    assert s.hook(f"{wrap}{prefix} something happened in the background") == "cogscribe: auto-curation is OFF - boom\n"


@pytest.mark.parametrize("prompt", [
    "[agent-deck from:abc] how do we deploy?", PASTE + "[agent-deck from:abc] how do we deploy?",
    PASTE + "an ordinary pasted text about deploys", "what does [INBOX] mean in the deploy log?",
    PASTE + PASTE + "[INBOX] only one paste tag is looked through"])
def test_a_request_is_no_notice(s, prompt):
    assert "hosting" in s.hook(prompt)


WATCH = '<pasted_content id="c3">\n[horde watch] a task finished\n</pasted_content id="c3">'


def test_words_typed_after_a_pasted_notice_are_a_request(s, monkeypatch):
    assert "hosting" in s.hook(f"{WATCH}\nhow do we deploy this?")
    monkeypatch.setattr(store, "recall", lambda *a, **k: pytest.fail("recall ran"))
    assert s.hook(WATCH + "\n") == s.hook(f"{WATCH}\n{WATCH}") == ""


@pytest.mark.parametrize("skipped", ["[INBOX] three new messages", "/compact now please", "yes"])
def test_a_skipped_prompt_moves_the_scan_on(s, skipped):
    s.hook(skipped)
    assert not s.state.exists()  # nothing to move before the first recall
    first = s.ask()
    s.answer()
    assert s.hook(skipped) == ""
    assert json.loads(s.state.read_text())["offset"] == s.path.stat().st_size
    assert s.ask() == ""
    s.compact()
    s.hook(skipped)
    assert s.ask() == first


def test_the_environment_adds_prefixes(s, monkeypatch):
    monkeypatch.setenv("COGSCRIBE_SKIP_PREFIXES", "[my bot]\n\n  \n[cron] ")
    assert s.hook("[my bot] nightly run finished") == s.hook("[cron] nightly run finished") == ""
    assert s.hook("[INBOX] three new messages") == ""
    assert "hosting" in s.hook()  # a blank line is no prefix


@pytest.mark.skipif(not model_available(), reason="bge-m3 not in local HF cache")
def test_with_the_real_recall(tmp_path, monkeypatch, capsys):
    s = Session(tmp_path, monkeypatch, capsys)
    note = s.mem / "hosting.md"
    note.write_text("---\nname: hosting\ndescription: Production runs on Coolify on Hetzner.\ntype: project\n---\nb\n")
    assert "Coolify" in s.ask()
    assert s.ask() == ""
    note.write_text(note.read_text().replace("Hetzner", "a Hetzner server"))
    assert "a Hetzner server" in s.ask()
