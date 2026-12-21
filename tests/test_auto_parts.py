"""cogscribe curate auto reads a long session in parts: each record once, in order, whatever Stops and failures do."""
import json
import os
import re
import subprocess
import time

import pytest
from autokit import err, queue, rec, stop, write

from cogscribe import auto, pending, transcript
from cogscribe.state import state_dir


def given(env):
    """The session words (w0, w1...) of each Claude call's extract."""
    return [re.findall(r"\bw\d+\b", " ".join(c["extracts"])) for c in env.calls()]


def words(n, start=0, size=300, age_s=90000):
    """n records of about `size` chars, a second apart."""
    return [rec(f"w{i} " + "x" * size, age_s - i) for i in range(start, start + n)]


def size(t):
    return t.stat().st_size


@pytest.fixture
def three(env, monkeypatch):
    """A session of nine records, three of which fit one run."""
    monkeypatch.setenv("COGSCRIBE_AUTO_MAX_CHARS", "1200")
    return queue(env, "s1", records=words(9))


def test_three_runs_give_each_record_once_in_order(env, three):
    for _ in range(3):
        assert "s1" in pending.load(env.mem)
        assert auto.run(env.mem) == 0, err(env)
    assert given(env) == [["w0", "w1", "w2"], ["w3", "w4", "w5"], ["w6", "w7", "w8"]]
    assert pending.load(env.mem) == {} and pending.progress(env.mem)["s1"]["offset"] == size(three)
    assert auto.run(env.mem) == 0 and len(env.calls()) == 3


def test_a_failed_second_run_repeats_that_part(env, three, monkeypatch):
    assert auto.run(env.mem) == 0
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "exit")
    assert auto.run(env.mem) == 1
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "ok")
    assert auto.run(env.mem) == 0 and auto.run(env.mem) == 0
    assert given(env) == [["w0", "w1", "w2"], ["w3", "w4", "w5"], ["w3", "w4", "w5"], ["w6", "w7", "w8"]]
    assert err(env) is None


def test_two_failures_on_a_part_move_past_it_and_name_the_range(env, three, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "requeue-noclear")  # a Stop during each run
    assert auto.run(env.mem) == 1 and "gave up" not in err(env)
    pending.add(env.mem, "s1", str(three))  # and one between them
    assert auto.run(env.mem) == 1
    end = sum(len(ln) for ln in three.read_bytes().splitlines(keepends=True)[:3])
    assert f"uncleared: curator says done; gave up on s1 bytes 0-{end}" in err(env) and "not cleared" not in err(env)
    assert "s1" in pending.load(env.mem)
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "ok")
    assert auto.run(env.mem) == 0 and err(env) is None
    assert given(env) == [["w0", "w1", "w2"]] * 2 + [["w3", "w4", "w5"]]


def test_the_failures_of_one_part_do_not_count_for_the_next(env, three, monkeypatch):
    for mode, rc in (("noclear", 1), ("ok", 0), ("noclear", 1)):
        monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
        assert auto.run(env.mem) == rc
    assert "not cleared: s1" in err(env) and "gave up" not in err(env)


def test_a_failed_part_is_repeated_as_it_was_though_more_text_settled(env, monkeypatch):
    monkeypatch.setenv("COGSCRIBE_AUTO_MIN_CHARS", "500")
    t = queue(env, "s1", idle_s=5, records=[*words(3), rec("w3 fresh", 5)])
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "noclear")
    assert auto.run(env.mem) == 1
    write(t, [*words(5), rec("w5 fresh", 5)])
    assert auto.run(env.mem) == 1
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "ok")
    monkeypatch.setenv("COGSCRIBE_AUTO_MIN_CHARS", "100")
    assert auto.run(env.mem) == 0  # w3 and w4 were never given, so they do not count as given up
    assert given(env) == [["w0", "w1", "w2"], ["w0", "w1", "w2"], ["w3", "w4"]]


def test_young_records_wait_until_they_settle(env, monkeypatch):
    monkeypatch.setenv("COGSCRIBE_AUTO_MIN_CHARS", "500")
    t = queue(env, "s1", idle_s=5, records=[*words(3), rec("w3 fresh", 5)])
    assert auto.run(env.mem) == 0
    assert given(env) == [["w0", "w1", "w2"]] and "s1" in pending.load(env.mem)  # still in use: it stays queued
    assert auto.run(env.mem) == 0 and len(env.calls()) == 1
    os.utime(t, (time.time() - 7200,) * 2)  # it went idle: all of it is settled
    assert auto.run(env.mem) == 0
    assert given(env)[1:] == [["w3"]] and pending.load(env.mem) == {}


@pytest.mark.parametrize("enough", [True, False])
def test_a_live_session_triggers_its_own_run_once_enough_text_settled(env, monkeypatch, spawns, enough):
    n = 80 if enough else 50  # about 330 chars each, against the default of 20000
    t = write(env.tmp / "live.jsonl", [*words(n), *[rec("y" * 9000, 3)] * 5], idle_s=0)
    assert stop(monkeypatch, env.mem, "live", t) == 0
    assert len(spawns) == enough
    monkeypatch.setattr(subprocess, "Popen", subprocess.Popen.real)
    assert auto.run(env.mem) == 0
    assert given(env) == ([[f"w{i}" for i in range(n)]] if enough else [])
    assert "live" in pending.load(env.mem)


@pytest.mark.parametrize("mode,moves", [("requeue", True), ("requeue-noclear", False)])
def test_a_stop_during_a_run_hides_neither_a_clear_nor_a_failure(env, monkeypatch, mode, moves):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
    t = queue(env, "s1")
    assert auto.run(env.mem) == (0 if moves else 1)
    assert pending.progress(env.mem)["s1"]["offset"] == (size(t) if moves else 0)
    assert "s1" in pending.load(env.mem)


def test_a_manual_clear_during_or_outside_a_run_never_moves_the_offset(env, monkeypatch):
    t = queue(env, "s1")
    assert pending.clear(env.mem, ["s1"]) == 1 and pending.progress(env.mem) == {}
    pending.add(env.mem, "s1", str(t))

    def plain_clear(d, parts, before):
        pending.clear(d, ["s1"])
        return 0, "", "", {"type": "result"}

    monkeypatch.setattr(auto, "_claude", plain_clear)
    assert auto.run(env.mem) == 1 and "not cleared: s1" in err(env)
    assert pending.progress(env.mem)["s1"]["offset"] == 0 and pending.load(env.mem) == {}


def test_a_killed_run_leaves_its_part_and_its_late_clear_drops_nothing(env, monkeypatch):
    t = queue(env, "s1")
    befores = []

    def killed(d, parts, before):
        befores.append(before)
        pending.clear(d, ["s1"], before)  # acknowledged, then the run dies before it could move the offset
        raise KeyboardInterrupt

    with monkeypatch.context() as m, pytest.raises(KeyboardInterrupt):
        m.setattr(auto, "_claude", killed)
        auto.run(env.mem)
    assert pending.progress(env.mem)["s1"]["offset"] == 0 and "s1" in pending.load(env.mem)

    def late(d, parts, before):
        assert pending.clear(d, ["s1"], befores[0]) == 0  # the first run's curator outlived it
        return 0, "", "", {"type": "result"}

    with monkeypatch.context() as m:
        m.setattr(auto, "_claude", late)
        assert auto.run(env.mem) == 1
    assert "s1" in pending.load(env.mem)
    assert auto.run(env.mem) == 0 and pending.progress(env.mem)["s1"]["offset"] == size(t)


def test_a_textless_stretch_over_the_read_cap_does_not_stall_the_session(env, monkeypatch):
    monkeypatch.setattr(transcript, "READ_CAP", 20_000)
    tool = rec([{"type": "tool_result", "tool_use_id": "t", "content": "z" * 1000}], 90000)
    t = queue(env, "s1", idle_s=5, records=[tool] * 60 + [rec("fresh", 5)])
    assert auto.run(env.mem) == 0 and env.calls() == []  # passed without Claude
    assert pending.progress(env.mem)["s1"]["offset"] == len((json.dumps(tool) + "\n").encode()) * 60
    write(t, [*[tool] * 60, *words(80), rec("fresh", 5)])
    assert auto.run(env.mem) == 0
    assert given(env) == [[f"w{i}" for i in range(80)]]


def test_an_idle_session_without_text_leaves_the_queue_without_claude(env):
    queue(env, "s1", records=[rec("meta", isMeta=True)])
    assert auto.run(env.mem) == 0
    assert env.calls() == [] and pending.load(env.mem) == {} and err(env) is None


def test_the_char_limit_is_shared_and_the_oldest_unread_text_goes_first(env, monkeypatch):
    monkeypatch.setenv("COGSCRIBE_AUTO_MAX_CHARS", "1200")
    queue(env, "z-long", idle_s=2000, records=words(4, age_s=50000) + words(2, start=4, age_s=20000))
    queue(env, "a-short", idle_s=7200, records=words(2, start=10, age_s=30000))
    for _ in range(3):
        assert auto.run(env.mem) == 0
    assert given(env) == [["w0", "w1", "w2"], ["w3", "w4", "w5"], ["w10", "w11"]]
    assert pending.load(env.mem) == {}


def test_a_transcript_smaller_than_its_offset_is_read_from_the_start(env):
    t = queue(env, "s1", records=words(5))
    assert auto.run(env.mem) == 0
    write(t, words(1, start=7), idle_s=7200)
    pending.add(env.mem, "s1", str(t))
    assert auto.run(env.mem) == 0
    assert given(env)[1] == ["w7"]


def test_progress_of_a_gone_transcript_is_dropped(env):
    t = queue(env, "s1")
    assert auto.run(env.mem) == 0 and "s1" in pending.progress(env.mem)
    t.unlink()
    auto.run(env.mem)
    assert pending.progress(env.mem) == {}


def test_half_a_surrogate_pair_does_not_fail_the_run(env):
    queue(env, "s1", records=[rec("w0 \ud83d")])
    assert auto.run(env.mem) == 0, err(env)
    assert given(env) == [["w0"]]


def test_a_corrupt_progress_file_starts_over(env):
    queue(env, "s1")
    (env.mem / ".cogscribe" / "curated.json").write_text("{half")
    assert auto.run(env.mem) == 0 and pending.load(env.mem) == {}


def test_triage_of_a_huge_transcript_is_quick(env):
    """A sparse stand-in for 200 MB: from a recent offset triage reads only what follows it."""
    t = env.tmp / "huge.jsonl"
    with t.open("wb") as f:
        f.truncate(200_000_000)
    write(t, [*words(20), rec("fresh", 5)], mode="a")
    pending.add(env.mem, "s1", str(t))
    q, at = pending.load(env.mem), {"s1": {"offset": 200_000_000}}
    t0 = time.perf_counter()
    *_, ready, unreadable = auto.triage(q, at, time.time())
    assert time.perf_counter() - t0 < 0.05 and ready == [] and unreadable == []


def test_a_resumed_session_with_a_small_failed_part_does_not_stall(env, monkeypatch):
    t = queue(env, "s1", records=words(2))  # idle, far under COGSCRIBE_AUTO_MIN_CHARS
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "noclear")
    assert auto.run(env.mem) == 1
    write(t, [*words(82), rec("fresh", 5)], idle_s=0)  # in use again, for good
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "ok")
    assert auto.run(env.mem) == 0 and auto.run(env.mem) == 0
    assert given(env) == [["w0", "w1"], ["w0", "w1"], [f"w{i}" for i in range(2, 82)]]


def test_a_run_that_could_not_finish_leaves_no_mark_on_the_session(env, monkeypatch):
    queue(env, "s1")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")  # no claude
    assert auto.run(env.mem) == 1 and "FileNotFoundError" in err(env)
    assert "run" not in pending.progress(env.mem)["s1"] and "fails" not in pending.progress(env.mem)["s1"]
    assert pending.clear(env.mem, ["s1"], time.time()) == 1 and pending.load(env.mem) == {}


@pytest.mark.parametrize("outage", ["api_error", "exit"])
def test_an_outage_never_costs_text(env, three, monkeypatch, outage):
    modes = ["noclear", outage, outage, outage, "ok", "noclear", outage, "noclear", "ok"]
    for mode in modes:
        monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
        assert auto.run(env.mem) == (mode != "ok")
        assert ("gave up on s1" in (err(env) or "")) == (len(env.calls()) == 8)  # the second real failure of part 2
    assert given(env) == [["w0", "w1", "w2"]] * 5 + [["w3", "w4", "w5"]] * 3 + [["w6", "w7", "w8"]]
    assert "not counted against the part" in (state_dir(env.mem) / auto.LOG_FILE).read_text()


def test_a_dropped_over_age_session_names_what_was_not_read(env, three):
    assert auto.run(env.mem) == 0
    at = pending.progress(env.mem)["s1"]["offset"]
    q = pending.load(env.mem)
    q["s1"]["ts"] = time.time() - 3 * 86400
    pending._save(env.mem, q)
    queue(env, "s2", queued_s=3 * 86400).unlink()
    assert auto.run(env.mem) == 0 and pending.load(env.mem) == {}
    log = (state_dir(env.mem) / auto.LOG_FILE).read_text()
    assert f"s1: bytes {at}-{size(three)} not read" in log and "s2: transcript not readable" in log


def test_a_dropped_over_age_session_that_shrank_was_not_read(env):
    t = queue(env, "s1", records=words(5))
    assert auto.run(env.mem) == 0
    write(t, words(1), idle_s=7200)  # a new transcript, smaller than the stored offset
    pending._save(env.mem, {"s1": {"transcript_path": str(t), "ts": time.time() - 3 * 86400}})
    assert auto.run(env.mem) == 0
    assert f"s1: bytes 0-{size(t)} not read" in (state_dir(env.mem) / auto.LOG_FILE).read_text()


@pytest.mark.parametrize("failure", ["uncleared", "claude", "fix-links", "missing"])
def test_lines_that_are_no_json_are_named_whatever_else_fails(env, monkeypatch, failure):
    from cogscribe import curate

    # s1 holds only such lines (or, for the first two, text as well) and is passed; s2 is not cleared
    t = queue(env, "s1", records=words(1) if failure in ("uncleared", "claude") else [rec("meta", isMeta=True)])
    with t.open("a") as f:
        f.write("{broken\n" * 3)
    os.utime(t, (time.time() - 7200,) * 2)
    queue(env, "s2", records=words(1, age_s=50000))

    def claude(d, parts, before):
        assert [g.c.sid for g in parts] == ["s1", "s2"]
        pending.clear(d, ["s1"], before)
        return (0, "", "", {"type": "result"}) if failure == "uncleared" else (None, "", "", None)

    if failure in ("uncleared", "claude"):
        monkeypatch.setattr(auto, "_claude", claude)
    elif failure == "missing":
        monkeypatch.setenv("PATH", "/usr/bin:/bin")
    else:
        def boom(*a, **k):
            raise curate.CurateError("store busy")

        monkeypatch.setattr(curate, "fix_links", boom)
    assert auto.run(env.mem) == 1
    line = f"s1 bytes 0-{size(t)}: 3 line(s) are no JSON"
    reason = {"uncleared": "uncleared: ", "claude": "timeout: ", "fix-links": "CurateError: store busy",
              "missing": "FileNotFoundError: "}[failure]
    assert f" {reason}" in err(env) and f"; passed unread: {line}" in err(env) and len(err(env)) <= 301
    assert line in (state_dir(env.mem) / auto.LOG_FILE).read_text()


def test_a_given_up_range_stays_on_record(env, three, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "noclear")
    assert auto.run(env.mem) == 1 and auto.run(env.mem) == 1
    end = pending.progress(env.mem)["s1"]["offset"]
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "ok")
    assert auto.run(env.mem) == 0 and auto.run(env.mem) == 0 and err(env) is None
    [s] = pending.progress(env.mem)["s1"]["skipped"]
    assert (s["from"], s["to"], s["why"]) == (0, end, "given up after 2 failed runs")


@pytest.mark.parametrize("text", [True, False])  # beside text the curator gets; in a session without any
def test_lines_that_are_no_json_reach_auto_error_once_passed(env, monkeypatch, text):
    t = queue(env, "s1", records=words(2) if text else [rec("meta", isMeta=True)])
    with t.open("a") as f:
        f.write("{broken\n" * 3)
    os.utime(t, (time.time() - 7200,) * 2)
    if text:
        monkeypatch.setenv("FAKE_CLAUDE_MODE", "noclear")
        assert auto.run(env.mem) == 1 and "no JSON" not in err(env)  # not passed: the part comes again
        monkeypatch.setenv("FAKE_CLAUDE_MODE", "ok")
    assert auto.run(env.mem) == 1
    assert f" not-json: s1 bytes 0-{size(t)}: 3 line(s) are no JSON" in err(env)
    [s] = pending.progress(env.mem)["s1"]["skipped"]
    assert (s["from"], s["to"], s["why"]) == (0, size(t), "3 line(s) are no JSON")
    assert pending.load(env.mem) == {} and len(env.calls()) == 2 * text
    assert "3 line(s) are no JSON" in (state_dir(env.mem) / auto.LOG_FILE).read_text()
