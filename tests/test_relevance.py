"""Which notes the hook prints: the loaded part of MEMORY.md, the switches that turn it off, and the two gates."""
import io
import json
from pathlib import Path

import numpy as np
import pytest

import bench_precision
from cogscribe import embed, relevance, store
from cogscribe.cli import _store_candidates, main
from cogscribe.relevance import (
    Calibration,
    index_loaded,
    loaded_part,
    overlap,
    select,
    visible_files,
)
from cogscribe.store import Hit, Hits

FIXTURES = Path(__file__).parent / "fixtures"
needs_model = pytest.mark.skipif(not embed.model_available(), reason="bge-m3 not in local HF cache")


def _lines(n, width=40, start=1):
    return [f"- {i:04d} ".ljust(width, "x") for i in range(start, start + n)]


# Every edge below was read from the requests of Claude Code 2.1.353 (PREC-1, cutprobe.py).
def test_cut_at_200_lines():
    assert loaded_part("\n".join(_lines(200)) + "\n").count("\n") == 199
    assert loaded_part("\n".join(_lines(400))).split("\n")[-1].startswith("- 0200")
    assert loaded_part("\n" * 5 + "\n".join(_lines(400))).split("\n")[-1].startswith("- 0200")  # leading blanks are free
    assert loaded_part("\n\n".join(_lines(300))).split("\n")[-2].startswith("- 0100")  # blanks in between count


@pytest.mark.parametrize("total, last", [(24_999, "- 0120"), (25_000, "- 0120"), (25_001, "- 0099")])
def test_cut_at_25000_characters_keeps_whole_lines(total, last):
    body = [*_lines(99, 249), "- 0100 ".ljust(total - 99 * 250, "x")]  # exactly `total` characters in 100 lines
    if total <= 25_000:
        assert loaded_part("\n".join(body)).split("\n")[-1].startswith("- 0100")
        last = "- 0100"  # nothing of what follows fits any more
    assert loaded_part("\n".join(body + _lines(20, 40, 101))).split("\n")[-1].startswith(last)


def test_characters_are_utf16_units():
    assert loaded_part("\n".join(f"- {i:04d} ж".ljust(200, "ж") for i in range(1, 151))).count("\n") == 123  # not bytes
    emoji = "\n".join(f"- {i:04d} " .ljust(8) + "😀" * 101 for i in range(1, 181))
    assert loaded_part(emoji).count("\n") == 117  # two units each


def test_frontmatter_and_block_comments_do_not_count():
    head = "---\na: b\n---\n<!--\nx\n-->\n"
    assert loaded_part(head + "\n".join(_lines(400))).startswith("- 0001")
    middle = "\n".join(_lines(100)) + "\n<!--\n" + "z\n" * 8 + "-->\n" + "\n".join(_lines(300, start=101))
    assert loaded_part(middle).split("\n")[-1].startswith("- 0200")
    assert "<!--" in loaded_part("- a line <!-- inline -->")


def test_only_a_first_line_that_is_too_long_is_cut_inside():
    assert len(loaded_part("- " + "x" * 30_000 + "\n- next")) == 25_000


def test_visible_files_stop_at_the_cut(tmp_path):
    for i in (200, 201):
        (tmp_path / f"n{i}.md").write_text("x")
    (tmp_path / "MEMORY.md").write_text("\n".join(f"- [n]({f'n{i}' if i != 7 else 'gone'}.md)" for i in range(1, 300)))
    st = (tmp_path / "n200.md").stat()
    assert visible_files(tmp_path) == {(st.st_dev, st.st_ino)}
    assert visible_files(tmp_path / "nowhere") == set()


@pytest.mark.parametrize("env, user, on", [
    ({}, None, True), ({}, False, False), ({"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}, True, False),
    ({"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "0"}, False, True), ({"CLAUDE_CODE_DISABLE_AUTO_MEMORY": ""}, None, True),
    ({"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "true"}, None, False), ({"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "0"}, None, True),
    ({"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "0"}, None, False)])
def test_index_loaded_switches(tmp_path, monkeypatch, env, user, on):
    monkeypatch.setattr(relevance, "MANAGED", tmp_path / "managed")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    if user is not None:
        (tmp_path / "settings.json").write_text(json.dumps({"autoMemoryEnabled": user}))
    assert index_loaded(tmp_path / "p", tmp_path / "p", tmp_path) is on


def test_index_loaded_settings_order(tmp_path, monkeypatch):
    monkeypatch.setattr(relevance, "MANAGED", tmp_path / "managed")

    def put(rel, text):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)

    def on():
        return index_loaded(tmp_path / "repo/sub", tmp_path / "repo", tmp_path / "cfg")

    put("cfg/settings.json", '{"autoMemoryEnabled": true}')
    put("repo/sub/.claude/settings.json", '{"autoMemoryEnabled": false}')
    assert not on()  # project over user
    put("repo/.claude/settings.local.json", '{"autoMemoryEnabled": true}')
    assert on()  # the local file at the repository root over the project's
    put("managed/managed-settings.json", '{"autoMemoryEnabled": false}')
    assert not on()
    put("managed/managed-settings.d/10.json", "not json")
    assert not on()  # a broken file is skipped


def test_overlap_counts_rare_tokens_only():
    notes = ["deploy with fly.toml in production", "deploy the docs", "deploy again", "deploy more", "deploy last"]
    o = overlap("[agent-deck from:ab-12]\nwhy does fly.toml deploy fail in production?", notes)
    assert o[0][0] == 1 and o[0][1] > 0  # the file name; "production"
    assert not o[1:].any()  # "deploy" is in every note


def _found(tmp_path, monkeypatch, notes, index):
    """notes: {name: cosine}. The neutral texts give every query mean 0 and deviation 1, so z = cosine."""
    monkeypatch.setattr(relevance, "calibration", lambda: ("t", Calibration((0, 1, 0, 0), strict=0.7, hidden=0.5)))
    monkeypatch.setattr(relevance, "_neutral", lambda name: np.array([[1.0], [-1.0]]))
    for n in notes:
        (tmp_path / f"{n}.md").write_text("body")
    if index is not None:
        (tmp_path / "MEMORY.md").write_text("".join(f"- [{n}]({n}.md)\n" for n in index))
    return Hits([Hit(n, "d", "project", str(tmp_path / f"{n}.md"), 0, c) for n, c in notes.items()], query=np.array([1.0]))


def test_hidden_notes_come_first_and_visible_ones_need_a_strong_match(tmp_path, monkeypatch):
    f = _found(tmp_path, monkeypatch, {"v1": 0.75, "v2": 0.9, "v3": 0.8, "v4": 0.6, "h1": 0.55, "h2": 0.45}, ["v1", "v2", "v3", "v4"])
    names = [h.name for h in select(tmp_path, "a prompt", f, 3)]
    assert names == ["h1", "v2", "v3"]  # h2 and v4 fail their gates, v1 is over the two-line limit
    assert [h.name for h in select(tmp_path, "a prompt", f, 1)] == ["h1"]


def test_without_a_loaded_index_every_note_is_hidden(tmp_path, monkeypatch):
    f = _found(tmp_path, monkeypatch, {"a": 0.55, "b": 0.6, "c": 0.4}, ["a", "b", "c"])
    assert select(tmp_path, "a prompt", f, 3) == []
    assert [h.name for h in select(tmp_path, "a prompt", f, 3, loaded=False)] == ["a", "b"]
    (tmp_path / "MEMORY.md").unlink()
    assert [h.name for h in select(tmp_path, "a prompt", f, 3)] == ["a", "b"]


def test_explicit_floor_and_uncalibrated_model(tmp_path, monkeypatch):
    f = _found(tmp_path, monkeypatch, {"a": 0.55, "b": 0.3}, None)
    monkeypatch.setenv("COGSCRIBE_RELEVANCE_FLOOR", "0.2")
    assert [h.name for h in select(tmp_path, "a prompt", f, 3)] == ["a", "b"]
    monkeypatch.delenv("COGSCRIBE_RELEVANCE_FLOOR")
    monkeypatch.setattr(relevance, "calibration", lambda: None)
    assert [h.name for h in select(tmp_path, "a prompt", f, 3)] == ["a"]  # the plain 0.35


def test_explicit_floor_is_a_minimum_for_visible_notes_too(tmp_path, monkeypatch):
    f = _found(tmp_path, monkeypatch, {"a": 0.75, "b": 0.95}, ["a", "b"])
    monkeypatch.setenv("COGSCRIBE_RELEVANCE_FLOOR", "0.9")
    assert [h.name for h in select(tmp_path, "a prompt", f, 3)] == ["b"]
    monkeypatch.setenv("COGSCRIBE_RELEVANCE_FLOOR", "0.99")
    assert select(tmp_path, "a prompt", f, 3) == []


def test_a_note_deleted_after_the_search_is_dropped_alone(tmp_path, monkeypatch):
    f = _found(tmp_path, monkeypatch, {"gone": 0.95, "v": 0.9, "h": 0.6}, ["gone", "v"])
    (tmp_path / "gone.md").unlink()
    assert [h.name for h in select(tmp_path, "a prompt", f, 3)] == ["h", "v"]


def test_only_the_store_claude_code_loads_has_a_loaded_index(tmp_path, monkeypatch, capsys):
    """Another store given with --dir, or the older lookup's fallback store, is not in the session's context."""
    monkeypatch.setattr(relevance, "MANAGED", tmp_path / "managed")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    start = tmp_path / "repo" / ".worktrees" / "x"
    start.mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(start))
    seen = []
    monkeypatch.setattr(store, "recall", lambda *a, **k: Hits())
    monkeypatch.setattr(relevance, "select", lambda d, p, found, k, loaded: seen.append(loaded) or found)

    def hook(*argv):
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "a prompt that is long enough"})))
        assert main(["hook", *argv]) == 0
        assert "OFF" not in capsys.readouterr().out
        return seen.pop()

    own, older = _store_candidates(str(start))
    older.mkdir(parents=True)
    assert hook() is False  # only the older lookup's store exists
    own.mkdir(parents=True)
    assert hook() is True and hook("--dir", str(own)) is True
    assert hook("--dir", str(older)) is False


@pytest.mark.parametrize("model", embed.MODELS, ids=lambda m: m.name)
def test_every_embedder_has_its_own_calibration(monkeypatch, model):
    monkeypatch.delenv("COGSCRIBE_EMBED_REPO", raising=False)
    monkeypatch.setattr(embed, "_chosen", {})
    monkeypatch.setattr(embed, "_cached", lambda m: ["graph", "tokenizer"] if m is model else None)
    assert relevance.calibration() == (model.name, relevance.CALIBRATION[model.name])


def test_unknown_model_has_no_calibration(monkeypatch):
    monkeypatch.setenv("COGSCRIBE_EMBED_REPO", "someone/else")
    assert relevance.calibration() is None


def test_hidden_gates_keep_the_fitted_silence():
    """Between the best off-topic cosine to silence and the lowest expected note of the bench sets (PREC-1 sweep)."""
    assert 0.42465 < relevance.CALIBRATION["fp32"].hidden <= 0.42485
    assert 0.43079 < relevance.CALIBRATION["int8"].hidden <= 0.43766


def test_an_unreadable_index_is_an_error_not_an_empty_one(tmp_path):
    (tmp_path / "MEMORY.md").mkdir()  # unreadable for root too, unlike a mode of 0
    with pytest.raises(IsADirectoryError):
        visible_files(tmp_path)


def test_neutral_vectors_ship_for_every_calibrated_model():
    for name in relevance.CALIBRATION:
        v = relevance._neutral(name)
        assert v.shape == (50, 1024) and np.allclose(np.linalg.norm(v, axis=1), 1, atol=1e-3)


@needs_model
def test_neutral_vectors_are_the_embedded_texts():
    cal = relevance.calibration()
    if cal is None:
        pytest.skip("uncalibrated model")
    texts = json.loads((FIXTURES / "neutral_texts.json").read_text())
    v = np.concatenate([embed.Embedder().encode([t]) for t in texts[::7]])
    # int8 vectors depend on the CPU (0.978 and up on Linux arm64 and emulated x86_64 against the shipped ones from Apple
    # silicon); another text's vector stays under 0.65
    assert (np.sum(v * relevance._neutral(cal[0])[::7], axis=1) > (0.999 if cal[0] == "fp32" else 0.97)).all()


@needs_model
def test_the_400_note_store_with_a_cut_index():
    """PREC-1's bar, through the hook: hidden notes print, off-topic prompts stay silent (measured 20 and 16 of 20)."""
    res = bench_precision.run(modes=("hook",))
    assert res["hook", "hidden"][0] >= 18 and res["hook", "nothing"][0] >= 15, res
