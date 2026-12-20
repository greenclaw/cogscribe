"""The embedder's constant block (embed.py) is the one place that names the model: the reuse key, the staleness check
and the missing-model message read it from there."""
import hashlib
import io
import json

import numpy as np
import pytest

from engram import embed, store
from engram.cli import main


class _Fake:
    """An embedder whose vectors depend on the model in force."""

    def encode(self, texts):
        seed = int(hashlib.sha256(embed.model_key().encode()).hexdigest()[:8], 16)
        return np.stack([np.random.default_rng([seed, len(t)]).random(8) for t in texts]).astype(np.float32)


@pytest.fixture
def mem(tmp_path, monkeypatch):
    monkeypatch.delenv("ENGRAM_EMBED_REPO", raising=False)
    monkeypatch.setattr(store, "Embedder", _Fake)
    (tmp_path / "a.md").write_text("---\nname: a\ndescription: the a note\ntype: project\n---\nbody\n")
    store.build_index(tmp_path)
    return tmp_path


def test_key_of_the_released_model_is_unchanged(monkeypatch):
    # stores indexed before the constant block keep their vectors
    monkeypatch.delenv("ENGRAM_EMBED_REPO", raising=False)
    monkeypatch.setattr(embed, "MODEL_REPO", "BAAI/bge-m3")
    monkeypatch.setattr(embed, "MODEL_FILES", ("onnx/model.onnx", "onnx/model.onnx_data", "tokenizer.json"))
    assert store._text_key("x") == hashlib.sha256(b"BAAI/bge-m3\0x").hexdigest()


def test_another_model_file_changes_the_key(monkeypatch):
    before = store._text_key("x")
    monkeypatch.setattr(embed, "MODEL_FILES", ("onnx/model_int8.onnx", "tokenizer.json"))
    assert store._text_key("x") != before


@pytest.mark.parametrize("switch", ["file", "repo"])
def test_a_model_switch_rebuilds_an_unchanged_store(mem, monkeypatch, switch):
    old = np.load(mem / ".engram" / "index.npy")
    assert not store._is_stale(mem)
    if switch == "file":
        monkeypatch.setattr(embed, "MODEL_FILES", ("onnx/model_int8.onnx", "tokenizer.json"))
    else:
        monkeypatch.setenv("ENGRAM_EMBED_REPO", "someone/other")
    assert store._is_stale(mem)
    store._ensure_fresh(mem)
    assert not np.array_equal(old, np.load(mem / ".engram" / "index.npy"))
    assert not store._is_stale(mem)


def test_missing_model_names_engram_setup(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "m"
    mem.mkdir()
    (mem / "a.md").write_text("---\nname: a\ndescription: the a note\ntype: project\n---\nbody\n")
    monkeypatch.setattr(embed.Embedder, "_instance", None)
    monkeypatch.setenv("ENGRAM_EMBED_REPO", "engram-test/absent")  # in no cache; local_files_only: no network
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "where is the application deployed to?"})))
    assert main(["hook", "--dir", str(mem)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("engram: semantic recall is OFF - ModelMissing: ") and "engram setup" in out
    assert out.count("\n") == 1
    assert main(["recall", "where is it deployed", "--dir", str(mem)]) == 1  # a clean error, not a traceback
    assert "engram setup" in capsys.readouterr().err


def test_download_uses_the_resumable_transfer(monkeypatch):
    import huggingface_hub
    from huggingface_hub import constants
    from huggingface_hub.utils._runtime import is_xet_available

    seen = []
    monkeypatch.setattr(constants, "HF_HUB_DISABLE_XET", False)
    monkeypatch.setattr(huggingface_hub, "hf_hub_download",
                        lambda repo, f, local_files_only: seen.append((f, local_files_only, is_xet_available())) or f)
    embed.download()
    assert seen == [(f, False, False) for f in embed.MODEL_FILES]
