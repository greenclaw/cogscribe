"""embed.py's model block is the one place that names the embedders: which one is used, the reuse key, the staleness check,
the reject floor and the missing-model message all follow it."""
import hashlib
import io
import json

import numpy as np
import pytest

from cogscribe import embed, rejections, store
from cogscribe.cli import main

FP32_KEY, INT8_KEY = "BAAI/bge-m3", "Xenova/bge-m3/onnx/sentence_transformers_int8.onnx"


class _Fake:
    """An embedder whose vectors depend on the model in force."""

    def encode(self, texts):
        seed = int(hashlib.sha256(embed.model_key().encode()).hexdigest()[:8], 16)
        return np.stack([np.random.default_rng([seed, len(t)]).random(8) for t in texts]).astype(np.float32)


@pytest.fixture
def cache(monkeypatch):
    """Set which models the local cache holds, as a new process finds it."""
    monkeypatch.delenv("COGSCRIBE_EMBED_REPO", raising=False)
    monkeypatch.delenv("COGSCRIBE_REJECT_SURFACE_FLOOR", raising=False)

    def _set(*names):
        monkeypatch.setattr(embed, "_chosen", {})
        monkeypatch.setattr(embed, "_cached", lambda m: ["graph", "tokenizer"] if m.name in names else None)

    return _set


@pytest.mark.parametrize(("names", "key", "available"), [
    (["fp32", "int8"], FP32_KEY, True), (["fp32"], FP32_KEY, True), (["int8"], INT8_KEY, True), ([], INT8_KEY, False)])
def test_fp32_where_cached_else_int8(cache, names, key, available):
    cache(*names)
    assert embed.model_key() == key and embed.model_available() is available


def test_key_of_existing_installs_is_unchanged(cache, monkeypatch):
    cache("fp32")  # stores indexed before there were two models keep their vectors
    assert store._text_key("x") == hashlib.sha256(b"BAAI/bge-m3\0x").hexdigest()
    cache("int8")
    assert store._text_key("x") != hashlib.sha256(b"BAAI/bge-m3\0x").hexdigest()
    monkeypatch.setenv("COGSCRIBE_EMBED_REPO", "someone/fp32-export")
    assert store._text_key("x") == hashlib.sha256(b"someone/fp32-export\0x").hexdigest()


def test_one_process_keeps_its_model(cache, monkeypatch):
    cache("int8")
    embed.active()
    monkeypatch.setattr(embed, "_cached", lambda m: ["graph", "tokenizer"])  # fp32 arrives meanwhile
    assert embed.active() is embed.INT8


@pytest.mark.parametrize(("before", "after"), [
    (["fp32"], ["int8"]), (["int8"], ["int8", "fp32"]), (["fp32"], "COGSCRIBE_EMBED_REPO")])
def test_a_model_switch_re_embeds_an_unchanged_store(tmp_path, monkeypatch, cache, before, after):
    monkeypatch.setattr(store, "Embedder", _Fake)
    for n in "ab":
        (tmp_path / f"{n}.md").write_text(f"---\nname: {n}\ndescription: note {n * 3}\ntype: project\n---\nbody\n")
    cache(*before)
    store.build_index(tmp_path)
    old = np.load(tmp_path / ".cogscribe" / "index.npy")
    assert not store._is_stale(tmp_path)
    if isinstance(after, str):
        monkeypatch.setenv(after, "someone/other")
    else:
        cache(*after)
    assert store._is_stale(tmp_path)
    store._ensure_fresh(tmp_path)
    new = np.load(tmp_path / ".cogscribe" / "index.npy")
    assert not (old == new).all(axis=1).any()  # no row of the old model is left
    assert not store._is_stale(tmp_path)


def test_reject_floor_is_the_models_unless_set(cache, monkeypatch):
    cache("fp32")
    assert rejections.floor() == 0.525
    cache("int8")
    assert rejections.floor() == embed.INT8.reject_floor != 0.525
    monkeypatch.setenv("COGSCRIBE_REJECT_SURFACE_FLOOR", "0.3")
    assert rejections.floor() == 0.3


def test_missing_model_names_cogscribe_setup(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.md").write_text("---\nname: a\ndescription: the a note\ntype: project\n---\nbody\n")
    monkeypatch.setattr(embed.Embedder, "_instance", None)
    monkeypatch.setenv("COGSCRIBE_EMBED_REPO", "cogscribe-test/absent")  # in no cache
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "where is the application deployed to?"})))
    assert main(["hook", "--dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("cogscribe: semantic recall is OFF - ModelMissing: ") and "cogscribe setup" in out
    assert out.count("\n") == 1
    assert main(["recall", "where is it deployed", "--dir", str(tmp_path)]) == 1  # a clean error, not a traceback
    assert "cogscribe setup" in capsys.readouterr().err


def test_a_switch_never_scores_old_rows_while_another_process_builds(tmp_path, monkeypatch, cache):
    import time

    monkeypatch.setattr(store, "Embedder", _Fake)
    monkeypatch.setattr(store, "_spawn_finish", lambda d: None)
    (tmp_path / "a.md").write_text("---\nname: a\ndescription: the a note\ntype: project\n---\nbody\n")
    cache("fp32")
    store.build_index(tmp_path)
    assert store.recall(tmp_path, "the a note", floor=-1)
    cache("int8")
    with store._lock(tmp_path):  # that process has not saved anything yet: the index still holds fp32 rows
        found = store.recall(tmp_path, "the a note", floor=-1, deadline=time.monotonic() + 0.5)
    assert list(found) == [] and found.building == (0, 1)


def test_a_partial_index_that_starts_with_a_rejection_row_is_kept(tmp_path, monkeypatch, cache):
    import time

    monkeypatch.setattr(store, "Embedder", _Fake)
    monkeypatch.setattr(store, "_spawn_finish", lambda d: None)
    note = "---\nname: {0}\ndescription: the {0} note\ntype: project\n---\n{1}\nDo not propose a daemon.\n"
    for n in "ab":
        (tmp_path / f"{n}.md").write_text(note.format(n, "body"))
    cache("fp32")
    store.build_index(tmp_path)
    (tmp_path / "a.md").write_text(note.format("a", "an edited body"))  # its rejection line is unchanged
    store._build(tmp_path, deadline=time.monotonic())  # out of time before a's new text is embedded
    assert store._load(tmp_path)[1][0].get("kind") == "rejection"
    with store._lock(tmp_path):
        found = store.recall(tmp_path, "the b note", floor=-1, deadline=time.monotonic() + 0.5)
    assert [h.name for h in found] == ["b"] and found.building == (1, 2)
