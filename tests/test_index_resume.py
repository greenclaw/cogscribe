"""A build is saved batch by batch and resumed; the prompt hook stops at its own budget and a detached process
finishes the index. Fake embedders — no model."""
import hashlib
import io
import json
import os
import signal
import subprocess
import sys
import time

import numpy as np
import pytest

from engram import store
from engram.cli import main

PROMPT = "a long enough prompt here"


def vec(text):
    v = np.frombuffer(hashlib.sha256(text.encode()).digest()[:8], dtype=np.uint8).astype(np.float32) + 1
    return v / np.linalg.norm(v)


class Fake:
    seen: list = []
    batch_s = 0.0
    fail_after = None  # encode raises once this many texts were embedded

    def encode(self, texts):
        texts = list(texts)
        if Fake.fail_after is not None and len(Fake.seen) >= Fake.fail_after:
            raise RuntimeError("no memory\nleft")
        if len(texts) > 1:
            time.sleep(Fake.batch_s)
        Fake.seen += texts
        return np.stack([vec(t) for t in texts])


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    Fake.seen, Fake.batch_s, Fake.fail_after = [], 0.0, None
    monkeypatch.setattr(store, "Embedder", Fake)
    monkeypatch.setenv("ENGRAM_RELEVANCE_FLOOR", "0")


@pytest.fixture
def spawned(monkeypatch):
    calls, real = [], subprocess.Popen  # only the index build is faked: the journal line's git runs
    monkeypatch.setattr(subprocess, "Popen",
                        lambda cmd, **k: calls.append((cmd, k)) if cmd[0] == sys.executable else real(cmd, **k))
    return calls


def notes(tmp_path, n):
    mem = tmp_path / "memory"
    mem.mkdir()
    for i in range(n):
        (mem / f"n{i:03}.md").write_text(f"---\nname: n{i:03}\ndescription: d-{i}\ntype: project\n---\nbody\n")
    return mem


def hook(monkeypatch, capsys, mem, prompt=PROMPT):
    capsys.readouterr()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": prompt})))
    assert main(["hook", "--dir", str(mem)]) == 0
    return capsys.readouterr().out


def assert_complete(mem, n):
    assert not store._is_stale(mem)
    mat, meta = store._load(mem)
    assert len(mat) == len(meta) == n
    for row, m in zip(mat, meta):
        assert np.allclose(row, vec(f"{m['name']}. {m['description']}\nbody"))


def test_budget_saves_spawns_and_recalls_over_what_is_there(tmp_path, monkeypatch, capsys, spawned):
    mem = notes(tmp_path, 10 * store.BATCH)
    Fake.batch_s = 0.1
    monkeypatch.setenv("ENGRAM_HOOK_BUDGET_S", "0.45")
    out = hook(monkeypatch, capsys, mem)
    done = len(store._load(mem)[1])
    assert 0 < done < 10 * store.BATCH and done % store.BATCH == 0
    assert out.splitlines()[-1] == f"engram: index is still building ({done}/{10 * store.BATCH} notes)"
    assert out.count("\n- [project]") == 3  # hits from the part that is there
    assert store._is_stale(mem)
    [(cmd, kw)] = spawned
    assert cmd[1:] == ["-P", "-m", "engram.cli", "index", "--resume", "--dir", str(mem)] and kw["start_new_session"]

    Fake.seen = []
    assert main(cmd[4:]) == 0  # what the detached process runs
    assert len(Fake.seen) == 10 * store.BATCH - done  # nothing embedded twice
    assert_complete(mem, 10 * store.BATCH)
    assert "building" not in hook(monkeypatch, capsys, mem) and len(spawned) == 1


def test_no_batch_starts_that_would_overrun(tmp_path, spawned):
    mem = notes(tmp_path, 4 * store.BATCH)
    Fake.batch_s = 0.4
    t0 = time.monotonic()
    found = store.recall(mem, PROMPT, deadline=t0 + 0.6)
    assert time.monotonic() - t0 < 0.6 and found.building == (store.BATCH, 4 * store.BATCH)


def test_budget_spent_before_the_first_batch(tmp_path, spawned):
    mem = notes(tmp_path, 3)
    found = store.recall(mem, PROMPT, deadline=time.monotonic())
    assert found == [] and found.building == (0, 3) and len(spawned) == 1


def test_a_held_lock_ends_the_wait_at_the_budget_without_a_spawn(tmp_path, monkeypatch, capsys, spawned):
    mem = notes(tmp_path, 3)
    store.build_index(mem)
    (mem / "n000.md").write_text("---\nname: n000\ndescription: d\ntype: project\ninvalidated_by: x\n---\nbody\n")
    (mem / "n001.md").unlink()
    monkeypatch.setenv("ENGRAM_HOOK_BUDGET_S", "0.3")
    with store._lock(mem):  # another open file: flock excludes it as another process
        t0 = time.monotonic()
        out = hook(monkeypatch, capsys, mem)
        took = time.monotonic() - t0
    assert 0.27 <= took < 1.5
    assert "engram: index is still building (1/2 notes)" in out and spawned == []
    assert "n002" in out and "n000" not in out and "n001" not in out  # nothing edited or deleted since is served


def test_a_killed_build_loses_at_most_the_batch_in_flight(tmp_path):
    mem = notes(tmp_path, 6 * store.BATCH)
    code = ("import sys, time, numpy as np\nfrom engram import store\nn = 0\n"
            "class E:\n    def encode(self, texts):\n        global n\n        n += 1\n"
            "        if n == 4:\n            print('in flight', flush=True); time.sleep(60)\n"
            "        return np.ones((len(list(texts)), 8), dtype=np.float32)\n"
            "store.Embedder = E\nstore.resume_index(sys.argv[1])")
    p = subprocess.Popen([sys.executable, "-c", code, str(mem)], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline() == "in flight\n"
    p.send_signal(signal.SIGKILL)
    p.wait()
    p.stdout.close()
    assert store._is_stale(mem) and len(store._load(mem)[1]) == 3 * store.BATCH
    assert store._ensure_fresh(mem) and len(Fake.seen) == 3 * store.BATCH


def test_a_partial_index_is_stale_even_with_every_note_row_present(tmp_path, spawned):
    mem = notes(tmp_path, 1)  # its rejection rows come after its note row, in another batch
    (mem / "n000.md").write_text("---\nname: n000\ndescription: d\ntype: project\n---\n"
                                 + "".join(f"Rejected: option {i}\n" for i in range(2 * store.BATCH)))
    Fake.fail_after = store.BATCH
    with pytest.raises(RuntimeError):
        store._ensure_fresh(mem)
    Fake.fail_after = None
    assert store._load(mem)[1][0]["name"] == "n000" and store._is_stale(mem)
    assert store._ensure_fresh(mem) and len(store._load(mem)[1]) == 2 * store.BATCH + 1


def test_a_failed_background_build_shows_on_the_next_prompt(tmp_path, monkeypatch, capsys, spawned):
    mem = notes(tmp_path, 3 * store.BATCH)
    Fake.fail_after = store.BATCH
    assert main(["index", "--resume", "--dir", str(mem)]) == 1
    Fake.fail_after = None
    line = "engram: index build failed - "
    out = hook(monkeypatch, capsys, mem, prompt="hi")  # shown on skipped prompts too
    assert out.startswith(line) and out.endswith("RuntimeError: no memory left\n") and out.count("\n") == 1
    assert line in hook(monkeypatch, capsys, mem)  # this prompt completes the index: the failure still shows once
    assert_complete(mem, 3 * store.BATCH)
    assert line not in hook(monkeypatch, capsys, mem)


def test_a_failed_spawn_is_recorded(tmp_path, monkeypatch, capsys):
    mem = notes(tmp_path, 3)
    monkeypatch.setenv("ENGRAM_HOOK_BUDGET_S", "0")

    real = subprocess.Popen

    def boom(cmd, **k):
        if cmd[0] == sys.executable:
            raise OSError("no processes left")
        return real(cmd, **k)

    monkeypatch.setattr(subprocess, "Popen", boom)
    assert "still building (0/3 notes)" in hook(monkeypatch, capsys, mem)
    assert "index build failed - " in (out := hook(monkeypatch, capsys, mem, "hi")) and "spawn: OSError" in out


def test_resume_on_a_missing_store_creates_nothing(tmp_path):
    assert main(["index", "--resume", "--dir", str(tmp_path / "nope")]) == 1
    assert not (tmp_path / "nope").exists()


def test_a_pair_from_two_saves_never_mixes_rows(tmp_path):
    mem = notes(tmp_path, 4)
    store.build_index(mem)
    mat, meta = store._load(mem)
    np.save(mem / ".engram/index.npy", mat[[1, 1, 2]])  # the matrix of another save
    got, rows = store._load_matching(mem)
    assert [m["name"] for m in rows] == ["n001", "n002"] and np.allclose(got, mat[[1, 2]])


def test_a_bad_budget_is_one_visible_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ENGRAM_HOOK_BUDGET_S", "soon")
    assert hook(monkeypatch, capsys, notes(tmp_path, 1)) == \
        "engram: semantic recall is OFF - ValueError: ENGRAM_HOOK_BUDGET_S must be a number, got 'soon'\n"


def test_the_detached_process_really_finishes_the_index(tmp_path):
    mem = notes(tmp_path, 3)
    store.build_index(mem)
    (mem / "n000.md").unlink()  # a delete-only rebuild: the real child needs no model
    store._spawn_finish(mem)
    end = time.monotonic() + 30
    while store._is_stale(mem) and time.monotonic() < end:
        time.sleep(0.05)
    assert_complete(mem, 2)
    assert not os.path.exists(mem / store.ERROR_FILE)
