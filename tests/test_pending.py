"""Pending-store: the Stop hook enqueues finished sessions for later (offline, gated) curation."""
import io
import json

import pytest

from cogscribe import pending
from cogscribe.cli import main


@pytest.fixture(autouse=True)
def _no_auto_spawn(monkeypatch):  # the Stop-hook trigger is tested in test_auto.py
    monkeypatch.setenv("COGSCRIBE_AUTO", "0")


@pytest.fixture
def mem(tmp_path):
    d = tmp_path / "mem"
    d.mkdir()
    return d


def test_add_and_load_roundtrip(mem):
    pending.add(mem, "s1", "/tmp/t1.jsonl")
    q = pending.load(mem)
    assert q["s1"]["transcript_path"] == "/tmp/t1.jsonl"


def test_add_dedups_by_session_id(mem):
    # Stop fires after EVERY response — repeated adds for one session collapse to the latest
    pending.add(mem, "s1", "/tmp/a.jsonl")
    pending.add(mem, "s1", "/tmp/b.jsonl")
    q = pending.load(mem)
    assert len(q) == 1 and q["s1"]["transcript_path"] == "/tmp/b.jsonl"


def test_two_sessions_queue_independently(mem):
    pending.add(mem, "s1", "/tmp/a.jsonl")
    pending.add(mem, "s2", "/tmp/b.jsonl")
    assert set(pending.load(mem)) == {"s1", "s2"}


def test_corrupt_queue_file_reads_as_empty(mem):
    (mem / ".cogscribe").mkdir()
    (mem / ".cogscribe" / "pending.json").write_text("{not json")
    assert pending.load(mem) == {}


def test_clear_all_and_by_id(mem):
    pending.add(mem, "s1", "/a")
    pending.add(mem, "s2", "/b")
    assert pending.clear(mem, ["s1"]) == 1
    assert set(pending.load(mem)) == {"s2"}
    assert pending.clear(mem) == 1
    assert pending.load(mem) == {}


# --- concurrency: the Stop hook's add races the curator's clear and bump -------------------------------------

def test_concurrent_add_and_clear_from_two_processes_lose_nothing(mem):
    import subprocess
    import sys

    pending._save(mem, {f"old-{i}": {"transcript_path": "/t", "ts": 1.0} for i in range(150)})
    adder = "import sys\nfrom cogscribe import pending\nfor i in range(150): pending.add(sys.argv[1], f'new-{i}', '/t')"
    clearer = "import sys\nfrom cogscribe import pending\nfor i in range(150): pending.clear(sys.argv[1], [f'old-{i}'])"
    procs = [subprocess.Popen([sys.executable, "-c", code, str(mem)]) for code in (adder, clearer)]
    assert [p.wait(timeout=120) for p in procs] == [0, 0]
    assert set(pending.load(mem)) == {f"new-{i}" for i in range(150)}  # no add lost, no cleared id put back


def test_a_held_queue_lock_is_waited_for(mem, monkeypatch):
    from cogscribe import journal

    with journal.store_lock(mem, 0, pending.LOCK) as held:
        assert held
        monkeypatch.setattr(pending, "LOCK_WAIT_S", 0.2)
        with pytest.raises(TimeoutError):
            pending.add(mem, "s1", "/a")
    pending.add(mem, "s1", "/a")
    assert "s1" in pending.load(mem)


# --- CLI (hook semantics: never block) ---------------------------------------

def _stdin(monkeypatch, text):
    monkeypatch.setattr("sys.stdin", io.StringIO(text))


def test_cli_add_enqueues_from_hook_json(mem, monkeypatch):
    _stdin(monkeypatch, json.dumps({"session_id": "abc", "transcript_path": "/tmp/t.jsonl"}))
    assert main(["pending", "add", "--dir", str(mem)]) == 0
    assert pending.load(mem)["abc"]["transcript_path"] == "/tmp/t.jsonl"


def test_cli_add_malformed_stdin_exits_zero(mem, monkeypatch):
    _stdin(monkeypatch, "not json at all")
    assert main(["pending", "add", "--dir", str(mem)]) == 0
    assert pending.load(mem) == {}


def test_cli_add_missing_dir_exits_zero_no_ghost(tmp_path, monkeypatch):
    _stdin(monkeypatch, json.dumps({"session_id": "abc", "transcript_path": "/t"}))
    assert main(["pending", "add", "--dir", str(tmp_path / "nope")]) == 0
    assert not (tmp_path / "nope").exists()


def test_clear_before_keeps_entries_queued_later(mem):
    pending.add(mem, "s1", "/a")
    cut = pending.load(mem)["s1"]["ts"]
    pending.add(mem, "s2", "/b")
    assert pending.clear(mem, ["s1", "s2"], before=cut) == 1
    assert set(pending.load(mem)) == {"s2"}


def test_cli_list_and_clear(mem, capsys):
    pending.add(mem, "s1", "/a")
    assert main(["pending", "list", "--dir", str(mem)]) == 0
    assert json.loads(capsys.readouterr().out)["s1"]["transcript_path"] == "/a"
    assert main(["pending", "clear", "--dir", str(mem)]) == 0
    assert pending.load(mem) == {}
