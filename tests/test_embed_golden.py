"""Golden vectors: a tokenizer (or tokenizer-settings) change that shifts embeddings fails here.

Values were recorded under tokenizers 0.23.3 and are identical under 1.0.0 (DEP-1 parity: same ids,
masks and vectors). A shift means every store's reused vectors (store._text_key) are stale.
"""
import hashlib
import json

import numpy as np
import pytest

from cogscribe import embed
from cogscribe.embed import Embedder, model_available

fp32 = pytest.mark.skipif(not model_available() or embed.active().name != "fp32", reason="fp32 bge-m3 not in local HF cache")

LONG = " ".join(f"token{i} слово{i}" for i in range(600))  # > 512 tokens: the truncation path
TEXTS = ["How do we deploy the application to production?", "Как мы выкатываем приложение в прод?", "short", LONG]
GOLDEN = [  # first 6 dims, rounded to 4 places, of encode(TEXTS) as one padded batch
    [-0.0324, 0.0199, -0.0464, 0.0357, -0.0064, -0.0264],
    [-0.0657, -0.0184, -0.0292, -0.0124, -0.0062, -0.0125],
    [-0.0557, 0.0481, -0.0315, -0.0002, -0.0462, -0.0396],
    [0.0081, -0.0024, -0.0098, -0.0477, -0.006, -0.0339],
]


@fp32
def test_batch_vectors_match_golden():
    np.testing.assert_allclose(Embedder().encode(TEXTS)[:, :6], GOLDEN, atol=1e-4)


@fp32
def test_padding_does_not_change_a_vector():
    batch = Embedder().encode(TEXTS)
    single = np.stack([Embedder().encode([t])[0] for t in TEXTS])
    assert np.abs(batch - single).max() < 1e-5


@fp32
def test_truncation_and_padding_settings():
    short, long_ = Embedder()._enc.encode_batch(["short", LONG])
    assert len(long_.ids) == 512 and len(short.ids) == 512  # truncated to 512; short padded to the longest
    assert sum(short.attention_mask) == 3 and short.attention_mask[3:] == [0] * 509  # padded positions masked
    assert short.ids[3:] == [0] * 509  # pad_id 0, as 0.x enable_padding() defaults


# int8 values depend on the CPU (measured 2026-12-20: up to 0.014 off on Linux arm64 and x86_64, cosine 0.98 and up), so
# they are pinned loosely; the token ids, which a tokenizer change would shift, are pinned exactly.
GOLDEN_INT8 = [
    [-0.0380, 0.0242, -0.0398, 0.0388, -0.0012, -0.0234],
    [-0.0695, -0.0208, -0.0252, -0.0167, -0.0074, -0.0062],
    [-0.0517, 0.0502, -0.0310, 0.0077, -0.0461, -0.0426],
    [0.0020, 0.0082, -0.0003, -0.0400, -0.0021, -0.0289],
]
IDS_SHA = "2dd8a99ab3075c56a405a73e52eee944ad83232d28c3a9deff274b7cc0e428e1"  # of both models: their tokenizer files differ, the ids do not


@pytest.mark.skipif(not embed._cached(embed.INT8), reason="int8 bge-m3 not in local HF cache")
def test_int8_embeds_each_text_alone_and_matches_golden(monkeypatch):
    monkeypatch.delenv("COGSCRIBE_EMBED_REPO", raising=False)
    monkeypatch.setattr(embed, "MODELS", (embed.INT8,))  # in use even where fp32 is cached too
    monkeypatch.setattr(embed, "_chosen", {})
    monkeypatch.setattr(Embedder, "_instance", None)
    e = Embedder()
    vecs = e.encode(TEXTS)
    ids = [e._enc.encode_batch([t])[0].ids for t in TEXTS]
    assert hashlib.sha256(json.dumps(ids).encode()).hexdigest() == IDS_SHA
    np.testing.assert_allclose(vecs[:, :6], GOLDEN_INT8, atol=0.02)
    # its vectors shift with the batch they are in, so a note embedded again later must not share one
    np.testing.assert_array_equal(vecs, np.stack([e.encode([t])[0] for t in TEXTS]))
