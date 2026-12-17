"""curate sweep: dated-lines + retired-subject candidates, invalidated filtering, acks.

Model-free parts run always; the neighbour pairing needs bge-m3 and skips without it (like test_recall).
"""
import json
from datetime import date

import pytest

from engram.cli import main
from engram.core import parse_note
from engram.embed import model_available
from engram.sweep import dated_lines, retirement

needs_model = pytest.mark.skipif(not model_available(), reason="bge-m3 not in local HF cache")


def _write(d, name, desc, body="", extra=""):
    p = d / f"{name}.md"
    p.write_text(f"---\nname: {name}\ndescription: {desc}\ntype: project\n{extra}---\n{body}\n", encoding="utf-8")
    return p


def _sweep(mem, capsys):
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(mem), "--json"]) == 0
    return json.loads(capsys.readouterr().out)


@pytest.fixture
def mem(tmp_path):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "api-access", "API access for the probe account",
           "2026-12-09: no API access yet, ask the owner before any probe\n2026-12-10: read-only API access granted")
    return d


def test_dated_lines_detection(mem):
    got = dated_lines(parse_note(mem / "api-access.md"))
    assert got["dates"] == ["2026-12-09", "2026-12-10"] and len(got["lines"]) == 2
    one_line = _write(mem, "x", "d", "2026-01-01 and 2026-02-02 on one line")
    same_date = _write(mem, "y", "seen 2026-01-01", "again 2026-01-01")
    not_iso = _write(mem, "z", "d", "12/09/2026 first\n10.12.2026 second")
    assert dated_lines(parse_note(one_line)) is None
    assert dated_lines(parse_note(same_date)) is None
    assert dated_lines(parse_note(not_iso)) is None
    desc_and_body = _write(mem, "w", "since 2026-03-01", "until 2026-02-01")  # description counts as a line
    assert dated_lines(parse_note(desc_and_body))["dates"] == ["2026-02-01", "2026-03-01"]


@pytest.mark.parametrize("text", [
    "The staging server was switched off on 2026-12-10", "Decommissioned last week", "the runner is RETIRED",
    "token deprecated", "this host no longer exists", "Сборочная машина выключена 2026-12-11",
    "сервис отключили", "стенд выведен из эксплуатации", "ключ списаны",
])
def test_retirement_marker_hits(tmp_path, text):
    assert retirement(parse_note(_write(tmp_path, "n", "d", text)))


@pytest.mark.parametrize("text", ["the file was removed", "flag disabled by default", "unsettled",
                                  "preretired"])
def test_retirement_marker_misses(tmp_path, text):
    assert retirement(parse_note(_write(tmp_path, "n", "d", text))) is None


def test_model_free_sweep_ack_and_invalidated(mem, capsys):
    _write(mem, "old-copy", "same", "2026-12-09: a\n2026-12-10: b", extra="invalidated_by: api-access\n")
    cands = _sweep(mem, capsys)
    assert [(c["kind"], c["name"]) for c in cands] == [("dated-lines", "api-access")]
    assert cands[0]["dates"] == ["2026-12-09", "2026-12-10"]
    assert not (mem / ".engram" / "index.npy").exists()  # no retiring note → no embedder, no index
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", cands[0]["key"], "unknown-key"]) == 0
    assert _sweep(mem, capsys) == []
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(mem)]) == 0 and capsys.readouterr().out == ""
    p = mem / "api-access.md"
    p.write_text(p.read_text() + "2026-12-11: full access\n")
    assert [c["name"] for c in _sweep(mem, capsys)] == ["api-access"]


def test_corrupt_acks_read_empty_and_missing_store(mem, capsys, tmp_path):
    (mem / ".engram").mkdir()
    (mem / ".engram" / "sweep-acks.json").write_text("{not json")
    assert len(_sweep(mem, capsys)) == 1
    assert main(["curate", "sweep", "--dir", str(tmp_path / "nope"), "--json"]) == 2


def test_multiline_description_lines_count_separately(tmp_path):
    p = tmp_path / "n.md"
    p.write_text("---\nname: n\ndescription: |\n  2026-01-01 old rule\n  2026-02-01 new rule\ntype: project\n---\nno dates\n")
    assert dated_lines(parse_note(p))["dates"] == ["2026-01-01", "2026-02-01"]


def test_ack_over_corrupt_file_warns(mem, capsys):
    (mem / ".engram").mkdir()
    (mem / ".engram" / "sweep-acks.json").write_text("{not json")
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", "k1"]) == 0
    assert "sweep-acks.json" in capsys.readouterr().err
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", "k2"]) == 0
    assert capsys.readouterr().err == ""  # a valid file merges silently
    assert json.loads((mem / ".engram" / "sweep-acks.json").read_text()) == ["k1", "k2"]


@needs_model
def test_neighbours_capped_and_ordered_by_raw_cosine(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "runner-off", "The build runner was switched off", "The build runner was switched off on 2026-12-10.")
    # Closest by raw cosine, but low importance + old date: recall's blended score ranks it down.
    (d / "runner-status.md").write_text(
        "---\nname: runner-status\ndescription: The build runner was switched off\ntype: reference\n"
        "updated: 2020-01-01\n---\nThe build runner was switched off.\n", encoding="utf-8")
    for i in range(8):  # weaker matches, top importance, dated today
        (d / f"runner-{i}.md").write_text(
            f"---\nname: runner-{i}\ndescription: Build runner how-to {i}\ntype: feedback\n"
            f"updated: {date.today().isoformat()}\n---\nRun job {i} on the build runner host.\n", encoding="utf-8")
    _write(d, "coffee", "The office coffee machine is on the third floor.")
    cands = [c for c in _sweep(d, capsys) if c["name"] == "runner-off"]
    cos = [c["neighbour"]["cosine"] for c in cands]
    assert len(cands) == 5 and cos == sorted(cos, reverse=True)
    assert cands[0]["neighbour"]["name"] == "runner-status"


def test_ack_and_json_are_exclusive(mem):
    with pytest.raises(SystemExit):
        main(["curate", "sweep", "--dir", str(mem), "--json", "--ack", "k"])


@needs_model
def test_two_retiring_neighbours_pair_once(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "runner-off", "The build runner was switched off", "The build runner was switched off on 2026-12-10.")
    _write(d, "runner-gone", "The build runner was decommissioned", "The build runner was decommissioned in December.")
    pairs = [frozenset((c["name"], c["neighbour"]["name"])) for c in _sweep(d, capsys)]
    assert pairs.count(frozenset(("runner-off", "runner-gone"))) == 1


def test_bad_note_fails_loud(mem, capsys):
    (mem / "bad.md").write_text("---\nname: bad\ndescription: [unclosed\n---\nx\n")
    assert main(["curate", "sweep", "--dir", str(mem), "--json"]) == 1
    assert "bad.md" in capsys.readouterr().err


@needs_model
def test_retired_subject_pairs_and_acks(mem, capsys):
    _write(mem, "staging-off", "Staging server status", "The staging server was switched off on 2026-12-10.")
    _write(mem, "staging-deploy", "How to deploy to the staging server",
           "Run the deploy script against the staging server host, then check its health page.")
    _write(mem, "staging-deploy-old", "How to deploy to the staging server",
           "Run the deploy script against the staging server host.", extra="invalidated_by: staging-off\n")
    _write(mem, "build-box-off", "Сборочная машина", "Сборочная машина выключена 2026-12-11.")
    _write(mem, "build-box-usage", "Как запускать сборки на сборочной машине",
           "Зайти по ssh на сборочную машину и запустить сборку скриптом build.sh.")
    _write(mem, "coffee", "The office coffee machine is on the third floor.")
    cands = _sweep(mem, capsys)
    dated = [c["name"] for c in cands if c["kind"] == "dated-lines"]
    pairs = {(c["name"], c["neighbour"]["name"]) for c in cands if c["kind"] == "retired-subject"}
    assert "api-access" in dated
    assert ("staging-off", "staging-deploy") in pairs and ("build-box-off", "build-box-usage") in pairs
    assert all("staging-deploy-old" not in (a, b) for a, b in pairs)
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", *[c["key"] for c in cands]]) == 0
    assert _sweep(mem, capsys) == []
    p = mem / "staging-deploy.md"
    p.write_text(p.read_text() + "Ask in the channel first.\n")
    back = _sweep(mem, capsys)
    assert ("staging-off", "staging-deploy") in {(c["name"], c["neighbour"]["name"]) for c in back}
