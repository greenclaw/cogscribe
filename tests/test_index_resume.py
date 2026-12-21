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
from types import SimpleNamespace

import numpy as np
import pytest

from cogscribe import store
from cogscribe.cli import main
from cogscribe.state import state_dir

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
    monkeypatch.setenv("COGSCRIBE_RELEVANCE_FLOOR", "0")


@pytest.fixture
def spawned(monkeypatch):
    calls, real = [], subprocess.Popen  # only the index build is faked: the journal line's git runs

    def popen(cmd, **k):
        if cmd[0] != sys.executable:
            return real(cmd, **k)
        calls.append((cmd, k))
        return SimpleNamespace(pid=os.getpid())

    monkeypatch.setattr(subprocess, "Popen", popen)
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
    monkeypatch.setenv("COGSCRIBE_HOOK_BUDGET_S", "0.45")
    out = hook(monkeypatch, capsys, mem)
    done = len(store._load(mem)[1])
    assert 0 < done < 10 * store.BATCH and done % store.BATCH == 0
    assert out.splitlines()[-1] == f"cogscribe: index is still building ({done}/{10 * store.BATCH} notes)"
    assert out.count("\n- [project]") == 3  # hits from the part that is there
    assert store._is_stale(mem)
    [(cmd, kw)] = spawned
    assert cmd[1:] == ["-P", "-m", "cogscribe.cli", "index", "--resume", "--dir", str(mem)] and kw["start_new_session"]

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
    assert store._ensure_fresh(mem, time.monotonic()) is False
    mat, meta = store._load(mem)  # _build itself ran and saved what it had: nothing
    assert len(mat) == len(meta) == 0 and Fake.seen == [] and len(spawned) == 1


def test_a_held_lock_ends_the_wait_at_the_budget_without_a_spawn(tmp_path, monkeypatch, capsys, spawned):
    mem = notes(tmp_path, 3)
    store.build_index(mem)
    (mem / "n000.md").write_text("---\nname: n000\ndescription: d\ntype: project\ninvalidated_by: x\n---\nbody\n")
    (mem / "n001.md").unlink()
    monkeypatch.setenv("COGSCRIBE_HOOK_BUDGET_S", "0.3")
    with store._lock(mem):  # another open file: flock excludes it as another process
        t0 = time.monotonic()
        out = hook(monkeypatch, capsys, mem)
        took = time.monotonic() - t0
    assert 0.27 <= took < 1.5
    assert "cogscribe: index is still building (1/2 notes)" in out and spawned == []
    assert "n002" in out and "n000" not in out and "n001" not in out  # nothing edited or deleted since is served


def test_a_killed_build_loses_at_most_the_batch_in_flight(tmp_path):
    mem = notes(tmp_path, 6 * store.BATCH)
    code = ("import sys, time, numpy as np\nfrom cogscribe import store\nn = 0\n"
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
    line = "cogscribe: index build failed - "
    out = hook(monkeypatch, capsys, mem, prompt="hi")  # shown on skipped prompts too
    assert out.startswith(line) and out.endswith("RuntimeError: no memory left\n") and out.count("\n") == 1
    assert line in hook(monkeypatch, capsys, mem)  # this prompt completes the index: the failure still shows once
    assert_complete(mem, 3 * store.BATCH)
    assert line not in hook(monkeypatch, capsys, mem)


def test_a_failed_spawn_is_recorded(tmp_path, monkeypatch, capsys):
    mem = notes(tmp_path, 3)
    monkeypatch.setenv("COGSCRIBE_HOOK_BUDGET_S", "0")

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
    np.save(mem / ".cogscribe/index.npy", mat[[1, 1, 2]])  # the matrix of another save
    got, rows, whole = store._load_matching(mem)
    assert not whole and [m["name"] for m in rows] == ["n001", "n002"] and np.allclose(got, mat[[1, 2]])


def test_a_bad_budget_is_one_visible_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("COGSCRIBE_HOOK_BUDGET_S", "soon")
    assert hook(monkeypatch, capsys, notes(tmp_path, 1)) == \
        "cogscribe: semantic recall is OFF - ValueError: COGSCRIBE_HOOK_BUDGET_S must be a number, got 'soon'\n"


def test_the_detached_process_really_finishes_the_index(tmp_path):
    mem = notes(tmp_path, 3)
    store.build_index(mem)
    (mem / "n000.md").unlink()  # a delete-only rebuild: the real child needs no model
    store._spawn_finish(mem)
    end = time.monotonic() + 30
    while store._is_stale(mem) and time.monotonic() < end:
        time.sleep(0.05)
    assert_complete(mem, 2)
    assert not os.path.exists(state_dir(mem) / store.ERROR_FILE)


def test_a_model_that_loads_past_the_budget_still_hands_over_and_exits_zero(tmp_path):
    mem = notes(tmp_path, 3)
    code = ("import sys, time\nfrom cogscribe import store\nfrom cogscribe.cli import main\n"
            "class Slow:\n    def __init__(self): time.sleep(60)\n"
            "store.Embedder = Slow\nstore._spawn_finish = lambda d: print('handed over')\n"
            "raise SystemExit(main(['hook', '--dir', sys.argv[1]]))")
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, "-c", code, str(mem)], input=json.dumps({"prompt": PROMPT}), text=True,
                       capture_output=True, env={**os.environ, "COGSCRIBE_HOOK_BUDGET_S": "1"}, timeout=30)
    assert time.monotonic() - t0 < 10 and p.returncode == 0, p.stderr
    assert p.stdout == ("handed over\ncogscribe: index is still building (0/3 notes)\n"
                        "cogscribe: no recall for this prompt - the embedding model did not load in time\n")


def test_a_model_that_fails_to_load_in_the_hook_is_one_line(tmp_path, monkeypatch, capsys, spawned):
    def boom():
        raise RuntimeError("no model")

    monkeypatch.setattr(store, "Embedder", boom)
    assert hook(monkeypatch, capsys, notes(tmp_path, 2)) == "cogscribe: semantic recall is OFF - RuntimeError: no model\n"


def test_a_killed_background_build_shows_on_the_next_prompt(tmp_path, monkeypatch, capsys, spawned):
    mem = notes(tmp_path, 3 * store.BATCH)
    monkeypatch.setenv("COGSCRIBE_HOOK_BUDGET_S", "0")
    line = "cogscribe: index build failed - the background build (pid "
    assert line not in hook(monkeypatch, capsys, mem)
    assert line not in hook(monkeypatch, capsys, mem, "hi")  # its pid (here: ours) is alive
    dead = subprocess.Popen(["true"])
    dead.wait()
    (state_dir(mem) / store.BUILD_FILE).write_text(str(dead.pid))
    assert line in hook(monkeypatch, capsys, mem, "hi") and line not in hook(monkeypatch, capsys, mem, "hi")
    (state_dir(mem) / store.BUILD_FILE).write_text(str(dead.pid))
    assert store.resume_index(mem) == 0 and line not in hook(monkeypatch, capsys, mem, "hi")


@pytest.mark.parametrize("added", [0, 1])
def test_a_killed_full_rebuild_keeps_the_old_vectors(tmp_path, added):
    n = 3 * store.BATCH
    mem = notes(tmp_path, n)
    store.build_index(mem)
    if added:
        (mem / "zz.md").write_text("---\nname: zz\ndescription: d\ntype: project\n---\nbody\n")
    Fake.seen, Fake.fail_after = [], store.BATCH
    with pytest.raises(RuntimeError):
        store.build_index(mem)
    assert len(store._load(mem)[1]) == n and store._is_stale(mem) == bool(added)
    Fake.fail_after = None
    store.build_index(mem)
    assert_complete(mem, n + added)


@pytest.mark.parametrize("save", [1, 3])
def test_a_kill_between_the_two_renames_loses_at_most_that_batch(tmp_path, monkeypatch, save):
    mem = notes(tmp_path, 5 * store.BATCH)
    real, metas = store._atomic_write, []

    def die(path, write):
        if path.name == "meta.json":
            metas.append(path)
            if len(metas) == save:
                raise KeyboardInterrupt  # index.npy of this save is in place, meta.json is the one before
        real(path, write)

    monkeypatch.setattr(store, "_atomic_write", die)
    with pytest.raises(KeyboardInterrupt):
        store._ensure_fresh(mem)
    monkeypatch.setattr(store, "_atomic_write", real)
    Fake.seen = []
    assert store._ensure_fresh(mem) and len(Fake.seen) == (5 - (save - 1)) * store.BATCH
    assert_complete(mem, 5 * store.BATCH)


@pytest.mark.parametrize("damage", ["empty", "truncated", "garbage", "another save", "gone"])
def test_a_damaged_matrix_is_rebuilt_not_silent(tmp_path, monkeypatch, capsys, damage):
    mem = notes(tmp_path, 4)
    store.build_index(mem)
    npy = mem / ".cogscribe/index.npy"
    whole = npy.read_bytes()
    if damage == "another save":
        np.save(npy, np.ones((4, 8), dtype=np.float32))
    elif damage == "gone":
        npy.unlink()
    else:
        npy.write_bytes({"empty": b"", "truncated": whole[:-9], "garbage": b"x" * 200}[damage])
    assert hook(monkeypatch, capsys, mem).count("\n- [project]") == 3
    assert_complete(mem, 4)


def test_an_index_damaged_after_the_check_is_one_visible_line(tmp_path, monkeypatch, capsys):
    mem = notes(tmp_path, 2)
    store.build_index(mem)
    monkeypatch.setattr(store, "_is_stale", lambda d: False)
    (mem / ".cogscribe/index.npy").write_bytes(b"")
    assert hook(monkeypatch, capsys, mem).startswith("cogscribe: semantic recall is OFF - RuntimeError: the index under ")


def test_a_relative_dir_still_searches_while_another_process_builds(tmp_path, monkeypatch, capsys, spawned):
    mem = notes(tmp_path, 3 * store.BATCH)
    monkeypatch.chdir(tmp_path)
    Fake.fail_after = store.BATCH
    assert main(["index", "--resume", "--dir", str(mem)]) == 1  # a part, with the detached build's absolute paths
    Fake.fail_after = None
    monkeypatch.setenv("COGSCRIBE_HOOK_BUDGET_S", "0.3")
    with store._lock(mem):
        out = hook(monkeypatch, capsys, "memory")
    assert out.count("\n- [project]") == 3 and f"({store.BATCH}/{3 * store.BATCH} notes)" in out


def test_an_error_that_cannot_be_written_leaves_the_pid_to_tell(tmp_path, monkeypatch, capsys, spawned):
    mem = notes(tmp_path, 2)
    dead = subprocess.Popen(["true"])
    dead.wait()
    (mem / ".cogscribe").mkdir()
    (state_dir(mem) / store.BUILD_FILE).write_text(str(dead.pid))
    Fake.fail_after = 0
    monkeypatch.setattr(store.journal, "record_error", lambda f, *a: f.write_text(""))  # what ENOSPC leaves
    assert main(["index", "--resume", "--dir", str(mem)]) == 1
    assert f"index build failed - the background build (pid {dead.pid}) ended" in hook(monkeypatch, capsys, mem, "hi")


def test_a_resolved_failure_is_shown_once_then_cleared(tmp_path, monkeypatch, capsys, spawned):
    mem = notes(tmp_path, 2)
    store.build_index(mem)
    bad = mem / "zz.md"
    bad.write_text("---\nname: [\n---\nb\n")
    assert main(["index", "--resume", "--dir", str(mem)]) == 1
    bad.unlink()  # the index matches the store again: nothing is left to build
    line = "cogscribe: index build failed - "
    assert line in hook(monkeypatch, capsys, mem) and line not in hook(monkeypatch, capsys, mem)


def test_a_bad_note_is_named_before_the_model_is_touched(tmp_path, monkeypatch, capsys, spawned):
    def boom():
        raise AssertionError("the model was loaded")

    monkeypatch.setattr(store, "Embedder", boom)
    mem = notes(tmp_path, 2)
    (mem / "clone.md").write_text("---\nname: clone\ndescription: a: b: c\n---\nb\n")
    out = hook(monkeypatch, capsys, mem)
    assert out.startswith("cogscribe: semantic recall is OFF - MemoryNoteError: ") and "clone.md" in out
    assert spawned == []
