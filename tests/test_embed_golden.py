"""Golden vectors: a tokenizer (or tokenizer-settings) change that shifts embeddings fails here.

Values were recorded under tokenizers 0.23.3 and are identical under 1.0.0 (DEP-1 parity: same ids,
masks and vectors). A shift means every store's reused vectors (store._text_key) are stale.
"""
import numpy as np
import pytest

from engram.embed import Embedder, model_available

pytestmark = pytest.mark.skipif(not model_available(), reason="bge-m3 not in local HF cache")

LONG = " ".join(f"token{i} слово{i}" for i in range(600))  # > 512 tokens: the truncation path
TEXTS = ["How do we deploy the application to production?", "Как мы выкатываем приложение в прод?", "short", LONG]
GOLDEN = [  # first 6 dims, rounded to 4 places, of encode(TEXTS) as one padded batch
    [-0.0324, 0.0199, -0.0464, 0.0357, -0.0064, -0.0264],
    [-0.0657, -0.0184, -0.0292, -0.0124, -0.0062, -0.0125],
    [-0.0557, 0.0481, -0.0315, -0.0002, -0.0462, -0.0396],
    [0.0081, -0.0024, -0.0098, -0.0477, -0.006, -0.0339],
]


def test_batch_vectors_match_golden():
    np.testing.assert_allclose(Embedder().encode(TEXTS)[:, :6], GOLDEN, atol=1e-4)


def test_padding_does_not_change_a_vector():
    batch = Embedder().encode(TEXTS)
    single = np.stack([Embedder().encode([t])[0] for t in TEXTS])
    assert np.abs(batch - single).max() < 1e-5


def test_truncation_and_padding_settings():
    short, long_ = Embedder()._enc.encode_batch(["short", LONG])
    assert len(long_.ids) == 512 and len(short.ids) == 512  # truncated to 512; short padded to the longest
    assert sum(short.attention_mask) == 3 and short.attention_mask[3:] == [0] * 509  # padded positions masked
    assert short.ids[3:] == [0] * 509  # pad_id 0, as 0.x enable_padding() defaults
